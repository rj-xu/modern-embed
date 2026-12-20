# `.agent/` — 项目专用 Agent 定义

本目录存放**面向本项目的专职 agent** 定义，遵循
[Common Agent Format (CAF)](https://commonagents.io/specification) v1.0 草案结构。

每个 agent 是一个独立目录，内含：

```
<agent-name>/
├── AGENT.md        # 必需：YAML frontmatter（元数据）+ Markdown 正文（指令）
├── skills/         # 可选：随附的 Agent Skill（每个含 SKILL.md）
└── references/     # 可选：按需读取的参考资料
```

## 与根目录 `AGENTS.md` 的区别

| 文件 | 读者 | 内容 |
|---|---|---|
| `AGENTS.md`（根） | 所有 AI 编码工具（Codex / Cursor / Copilot / Claude Code 等） | 仓库级通用指令：构建命令、代码风格、架构红线、验证流程 |
| `.agent/<name>/AGENT.md` | 特定专职 agent | 某个子系统的深度上下文与专属工作流 |
| `.agent/<name>/references/` | 对应 agent 按需加载 | 细节资料（寄存器表、跳转模式等） |

按 CAF 规范，`AGENT.md` **不应**放在仓库根目录——根级 `AGENT.md` 会被当作
`AGENTS.md` 的别名，而后者承载的是仓库级指令。本项目因此把根级文件命名为
`AGENTS.md`（复数，开放标准），把专职 agent 放在 `.agent/` 下。

## 当前 agent

| Agent | 职责 | 触发时机 |
|---|---|---|
| [`hbf-driver-engineer`](hbf-driver-engineer/AGENT.md) | HBF 控制器驱动与寄存器真源 | 增删寄存器、改命令语义、写访问序列、自检失败 |
| [`boot-chain-engineer`](boot-chain-engineer/AGENT.md) | BootROM→Bootloader→Firmware 启动链 | 加阶段、改跳转地址、跳转失败、内存布局调整 |
| [`sim-model-engineer`](sim-model-engineer/AGENT.md) | QEMU / Renode 模型与三方同步 | 寄存器变更后同步模型、移植到新模拟器、模型与固件不一致 |

## 新增 agent

1. 建目录 `.agent/<name>/`
2. 写 `AGENT.md`，**必须**以 YAML frontmatter 开头，且包含 `name` 与
   `description` 两个必填字段；`name` 只能用小写字母、数字和连字符，
   且必须等于目录名。
3. 可选：`references/` 放资料，`skills/` 放技能（每个技能一个目录，
   内含 `SKILL.md`，同样带 frontmatter）。
