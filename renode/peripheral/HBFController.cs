// Renode C# peripheral model: HBF controller (engineering approximation, NOT cycle-accurate).
// Register offsets mirror common/include/hbf_regs.h exactly.
// Hot-load with: (monitor) include @HBFController.cs
using System;
using System.IO;
using Antmicro.Renode.Core;
using Antmicro.Renode.Core.Structure.Registers;
using Antmicro.Renode.Logging;
using Antmicro.Renode.Peripherals;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.GPIOPort;
using Antmicro.Renode.Time;

namespace Antmicro.Renode.Peripherals.Miscellaneous
{
    public class HBFController : IPeripheral, IDoubleWordPeripheral, IBytePeripheral, IKnownSize,
        IProvidesRegisterCollection<DoubleWordRegisterCollection>
    {
        private enum Registers : long
        {
            Control       = 0x00,
            Status        = 0x04,
            Command       = 0x08,
            AddrLo        = 0x0C,
            AddrHi        = 0x10,
            Length        = 0x14,
            BlockIdx      = 0x18,
            DmaSrc        = 0x20,
            DmaDst        = 0x24,
            DmaLen        = 0x28,
            DmaCtrl       = 0x2C,
            IntEnable     = 0x30,
            IntStatus     = 0x34,
            Id            = 0x40,
            Capacity      = 0x44,
            PageSize      = 0x48,
            BlockSize     = 0x4C,
            Version       = 0x50,
        }

        private const int BufferA = 0x1000;
        private const int BufferB = 0x2000;
        private const int PageSize = 4096;
        private const int BlockSize = 128 * 1024;
        private const uint HbfId = 0x48424631; // "HBF1"

        // Commands
        private const uint CmdRead = 0x01;
        private const uint CmdProgram = 0x02;
        private const uint CmdEraseBlock = 0x03;
        private const uint CmdReadId = 0x06;

        public GPIO IRQ { get; }
        public DoubleWordRegisterCollection RegistersCollection { get; }
        public long Size => 0x3000;

        private readonly byte[] bufferA = new byte[PageSize];
        private readonly byte[] bufferB = new byte[PageSize];
        private readonly byte[] media = new byte[64 * 1024 * 1024]; // 64 MiB sparse-ish backing
        private bool irqPending;
        private bool irqEnable;
        private bool busy;
        private ulong delayUs = 0; // configurable NAND delay; 0 = immediate

        public HBFController(IMachine machine)
        {
            IRQ = new GPIO();
            RegistersCollection = new DoubleWordRegisterCollection(this);

            RegistersCollection.DefineRegister((long)Registers.Control)
                .WithFlag(0, FieldMode.Read | FieldMode.Write, name: "EN")
                .WithFlag(1, FieldMode.Write, name: "SW_RST",
                    writeCallback: (_, v) => { if (v) Reset(); })
                .WithFlag(2, FieldMode.Read | FieldMode.Write, name: "DMA_EN")
                .WithFlag(3, FieldMode.Read | FieldMode.Write, name: "GIE",
                    writeCallback: (_, v) => { irqEnable = v; UpdateIrq(); });

            RegistersCollection.DefineRegister((long)Registers.Status)
                .WithFlag(0, FieldMode.Read, valueProviderCallback: _ => busy, name: "BUSY")
                .WithFlag(1, FieldMode.Read, valueProviderCallback: _ => !busy, name: "READY")
                .WithFlag(2, FieldMode.Read, valueProviderCallback: _ => false, name: "ERROR");

            RegistersCollection.DefineRegister((long)Registers.Command)
                .WithValueField(0, 32, FieldMode.Write, name: "CMD",
                    writeCallback: (_, v) => ExecuteCommand((uint)v));

            RegistersCollection.DefineRegister((long)Registers.AddrLo)
                .WithValueField(0, 32, FieldMode.Read | FieldMode.Write, name: "ADDR_LO");
            RegistersCollection.DefineRegister((long)Registers.AddrHi)
                .WithValueField(0, 32, FieldMode.Read | FieldMode.Write, name: "ADDR_HI");
            RegistersCollection.DefineRegister((long)Registers.Length)
                .WithValueField(0, 32, FieldMode.Read | FieldMode.Write, name: "LEN");
            RegistersCollection.DefineRegister((long)Registers.BlockIdx)
                .WithValueField(0, 32, FieldMode.Read | FieldMode.Write, name: "BLOCK_IDX");

            RegistersCollection.DefineRegister((long)Registers.IntEnable)
                .WithFlag(0, FieldMode.Read | FieldMode.Write, name: "DONE_EN");
            RegistersCollection.DefineRegister((long)Registers.IntStatus)
                .WithFlag(0, FieldMode.WriteOneToClear, name: "DONE",
                    writeCallback: (_, __) => { irqPending = false; UpdateIrq(); });

            RegistersCollection.DefineRegister((long)Registers.Id)
                .WithValueField(0, 32, FieldMode.Read, valueProviderCallback: _ => HbfId, name: "ID");
            RegistersCollection.DefineRegister((long)Registers.Capacity)
                .WithValueField(0, 32, FieldMode.Read, valueProviderCallback: _ => 16384u, name: "CAPACITY");
            RegistersCollection.DefineRegister((long)Registers.PageSize)
                .WithValueField(0, 32, FieldMode.Read, valueProviderCallback: _ => (uint)PageSize, name: "PAGE_SIZE");
            RegistersCollection.DefineRegister((long)Registers.BlockSize)
                .WithValueField(0, 32, FieldMode.Read, valueProviderCallback: _ => (uint)BlockSize, name: "BLOCK_SIZE");
            RegistersCollection.DefineRegister((long)Registers.Version)
                .WithValueField(0, 32, FieldMode.Read, valueProviderCallback: _ => 0x00010000u, name: "VERSION");

            Reset();
        }

        public uint ReadDoubleWord(long offset)
        {
            if (offset >= BufferA && offset < BufferA + PageSize)
                return BitConverter.ToUInt32(bufferA, (int)(offset - BufferA));
            if (offset >= BufferB && offset < BufferB + PageSize)
                return BitConverter.ToUInt32(bufferB, (int)(offset - BufferB));
            return RegistersCollection.Read(offset);
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            if (offset >= BufferA && offset < BufferA + PageSize)
            {
                var bytes = BitConverter.GetBytes(value);
                Array.Copy(bytes, 0, bufferA, (int)(offset - BufferA), 4);
                return;
            }
            if (offset >= BufferB && offset < BufferB + PageSize)
            {
                var bytes = BitConverter.GetBytes(value);
                Array.Copy(bytes, 0, bufferB, (int)(offset - BufferB), 4);
                return;
            }
            RegistersCollection.Write(offset, value);
        }

        /* The page buffers are byte addressable and the driver fills and reads
         * them byte by byte, so the model has to answer byte accesses as well.
         * Without IBytePeripheral Renode rejects them with
         * "Attempted Byte read isn't supported by the peripheral". */
        public byte ReadByte(long offset)
        {
            if (offset >= BufferA && offset < BufferA + PageSize)
            {
                return bufferA[(int)(offset - BufferA)];
            }
            if (offset >= BufferB && offset < BufferB + PageSize)
            {
                return bufferB[(int)(offset - BufferB)];
            }

            long wordOffset = offset & ~3L;
            int shift = (int)(offset & 3L);
            return (byte)(ReadDoubleWord(wordOffset) >> (8 * shift));
        }

        public void WriteByte(long offset, byte value)
        {
            if (offset >= BufferA && offset < BufferA + PageSize)
            {
                bufferA[(int)(offset - BufferA)] = value;
                return;
            }
            if (offset >= BufferB && offset < BufferB + PageSize)
            {
                bufferB[(int)(offset - BufferB)] = value;
                return;
            }

            // Register area: read-modify-write the containing double word.
            long wordOffset = offset & ~3L;
            int shift = (int)(offset & 3L);
            uint word = ReadDoubleWord(wordOffset);
            uint mask = 0xFFu << (8 * shift);
            word = (word & ~mask) | ((uint)value << (8 * shift));
            WriteDoubleWord(wordOffset, word);
        }

        private void ExecuteCommand(uint cmd)
        {
            busy = true;
            ulong addr = ((ulong)RegistersCollection.Read((long)Registers.AddrHi) << 32) |
                         RegistersCollection.Read((long)Registers.AddrLo);
            uint len = (uint)RegistersCollection.Read((long)Registers.Length);
            if (len > PageSize) len = PageSize;

            switch (cmd)
            {
                case CmdRead:
                    Array.Copy(media, (int)addr, bufferA, 0, (int)len);
                    break;
                case CmdProgram:
                    Array.Copy(bufferA, 0, media, (int)addr, (int)len);
                    break;
                case CmdEraseBlock:
                    uint blk = (uint)RegistersCollection.Read((long)Registers.BlockIdx);
                    for (int i = 0; i < BlockSize; i++) media[(int)((ulong)blk * BlockSize) + i] = 0xFF;
                    break;
                case CmdReadId:
                    break; // ID register is read-only constant
                default:
                    break;
            }

            // Completion (immediate in this approximation; delayUs reserved for future use).
            busy = false;
            irqPending = true;
            UpdateIrq();
        }

        private void UpdateIrq()
        {
            IRQ.Set(irqEnable && irqPending);
        }

        private static void FillErased(byte[] buffer)
        {
            // Array.Fill only exists on .NET Core; Renode's embedded runtime is
            // .NET Framework 4.x, so the fill has to be a loop.
            for (int i = 0; i < buffer.Length; i++)
            {
                buffer[i] = 0xFF;
            }
        }

        public void Reset()
        {
            RegistersCollection.Reset();
            FillErased(bufferA);
            FillErased(bufferB);
            FillErased(media);
            busy = false;
            irqPending = false;
            irqEnable = false;
            IRQ.Set(false);
        }
    }
}
