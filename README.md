# Meccha Chameleon UE 5.8.4 Compat v1.3.2

面向 **Windows 10/11 x64** 的 MECCHA CHAMELEON 工具兼容层，适配游戏更新后的 Unreal Engine 5.8.4 对象系统。

## 兼容性

| 项目 | 支持情况 |
|---|---|
| Windows 10/11 x64 | 支持 |
| AMD Ryzen / Threadripper / EPYC | 支持（AMD64/x64） |
| Intel x64 | 支持 |
| AMD Radeon GPU | 使用 Qt/Windows Overlay，不调用 CUDA、NVAPI 等 NVIDIA 专属接口 |
| NVIDIA GPU | 支持 |
| Windows on ARM | 未适配 |

## 使用 Release 包

1. 下载 `Meccha-Chameleon-UE584-Compat-v1.3.2-win-x64.zip` 并完整解压。
2. 从 Steam 启动 **MECCHA CHAMELEON**，等待进入主菜单。
3. 双击 `Meccha Chameleon Tools (UE5.8.4 Fixed).exe`。
4. 正常情况下会出现工具菜单和透明 Overlay。

## v1.3.2 操作

- 玩家页新增 **Survivor Guard / 自动闪避（F8）** 复选框。
- `F8`：切换自动闪避。猎人进入 10 米范围时，工具按远离方向自动执行 WASD 并周期跳跃，不会传送角色。
- 玩家页新增 **NoClip / 穿墙隐藏（F7）**。开启后手动走入障碍物；离开障碍物后按 F7 恢复碰撞。
- `Insert` / `F1`：显示或隐藏工具菜单。
- `End`：退出工具。
- 玩家 ESP 默认只显示相机周围 **75 米**；远距离、已死亡、观战 Pawn 和失配的 Pawn/PlayerState 会被过滤。
- 切换到浏览器、桌面或其他程序时，Overlay 会自动隐藏；回到游戏后恢复。

如需改变距离，可在启动工具前设置环境变量（数值单位为厘米）：

```powershell
$env:MECCHA_PLAYER_ESP_MAX_DISTANCE_CM = '5000' # 50 米
```

Survivor Guard 是自动逃生输入，不是锁血或服务器无敌；关闭后会立即释放工具按下的移动键。

NoClip 修改本地幸存者的 `Actor.bActorEnableCollision @ +0x5D`（掩码 `0x01`）。游戏服务器可能进行位置纠正；请先在障碍物外关闭再退出工具。

不要只复制 EXE；`fixed_runtime`、`py312`、`tool.exe_extracted` 必须与 EXE 保持同级。

## 本次适配

- 从 `UObjectBaseInit` 静态引用链定位 `GUObjectArray`：RVA `0xB0058C0`。
- 适配 UE 5.8.4 `FChunkedFixedUObjectArray` 字段布局。
- 适配 `FUObjectItem`：对象指针由 `+0` 移至 `+8`。
- `Player.PlayerController` 改由 `LocalPlayer.PlayerController` 解析。
- 固定旧版自动更新检查，避免启动时出现 `Update Failed` 模态弹窗。
- 启动器和运行时路径全部相对化，可从任意目录运行。
- 排除 `BP_SpectatePawn`、`Dead@0x5AA`、零血量及 Pawn/PlayerState 回链不一致对象。
- 玩家 ESP 最大距离为 7500 cm（75 米）。
- Overlay 仅在游戏进程位于前台时显示。
- `F8` 幸存者自动闪避：猎人 1000 cm 内按相机方向计算远离键并周期跳跃。

## 从源码构建 Release

准备好现有运行载荷目录，其中至少包含：

```text
RUNTIME_ROOT/
├─ py312/
└─ tool.exe_extracted/
```

执行：

```powershell
./scripts/build-release.ps1 -RuntimeRoot 'D:\mc_tool' -Version '1.3.0'
```

输出位于 `dist/`。构建脚本使用 Windows 自带的 .NET Framework 4.8 x64 编译器生成小型 `winexe` 启动器。

## 验证状态

- 核心初始化：通过
- `GUObjectArray/FNamePool/GEngine`：通过
- 24 个运行偏移解析：通过
- `UWorld`、相机、Actor 枚举：通过
- 菜单与 Overlay 窗口：通过
- 实际 PlayerArray：9 人场景中已正确排除观察者，并保留 7 个活跃角色
- Survivor Guard 菜单开关与配置同步：通过
- 自动闪避方向与猎人实战逃生效果：待对局复测

## 日志和回滚

- Python 启动异常：`fixed_runtime/fixed_launcher.log`
- 原始工具文件不会被改写；关闭修复版后即可回滚。

补丁源码使用 MIT License；打包时带入的第三方运行载荷按其原有许可处理，参见 `THIRD_PARTY_NOTICES.md`。
