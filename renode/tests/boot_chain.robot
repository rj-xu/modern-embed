*** Settings ***
Suite Setup       Setup
Suite Teardown    Teardown
Test Teardown     Test Teardown
Resource          ${RENODEKEYWORDS}

*** Test Cases ***
Boot Three Stages And HBF Self-Test
    Execute Command    mach create
    ${peripheral}=    Set Variable    ${CURDIR}/../peripheral/HBFController.cs
    Execute Command    include @${peripheral}
    ${platform}=    Set Variable    ${CURDIR}/../platform/hbf_m7.repl
    Execute Command    machine LoadPlatformDescription @${platform}

    ${out}=    Set Variable    ${CURDIR}/../../out
    Execute Command    sysbus LoadELF @${out}/Firmware/Renode/Debug/Firmware.elf
    Execute Command    sysbus LoadELF @${out}/Bootloader/Renode/Debug/Bootloader.elf
    Execute Command    sysbus LoadELF @${out}/BootROM/Renode/Debug/BootROM.elf
    Execute Command    sysbus.cpu VectorTableOffset 0x0

    Create Terminal Tester    sysbus.uart0
    Start Emulation

    Wait For Line On Uart    [BootROM] stage1 start
    Wait For Line On Uart    [Bootloader] stage2 start
    Wait For Line On Uart    [Firmware] stage3 start
    Wait For Line On Uart    [HBF] readback OK
    Wait For Line On Uart    [Firmware] HBF self-test PASS
