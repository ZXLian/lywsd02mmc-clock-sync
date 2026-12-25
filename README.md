# lywsd02mmc-clock-sync

> 用 Windows 蓝牙给小米米家电子温湿度计 Pro（LYWSD02MMC）每日自动对时，附带电量读取。
> Daily clock sync for the Xiaomi LYWSD02MMC e-ink thermometer over BLE GATT.

## 这个项目做什么 / 不做什么

| 能力 | 说明 |
| --- | --- |
| ✅ 自动校时 | 每天一次，把电脑当前时间写入墨水屏温湿度计，解决该型号「越走越快」的问题 |
| ✅ 读取电量 | 每次对时顺带读取电池百分比并记录到日志 |
| ✅ 验证链路 | 提供 `--verify` 模式：先故意写慢 1 小时，确认屏幕变化后自动写回正确时间 |
| ❌ 不读温湿度数值 | 该型号的温/湿度广播是 AES 加密的，需要 bindkey；本项目**不碰**密钥、不碰米家云 |
| ❌ 不刷固件、不改配网 | 仅写设备的时间特征值，随时可再次校正，无永久性改动 |

## 目录结构

```
lywsd02mmc-clock-sync/
├── lywsd02mmc_clock.py   # 主程序（单文件，Python 3）
├── requirements.txt      # 依赖清单
├── run-sync.bat          # 通用一键运行模板（不含任何 MAC，读环境变量）
├── README.md             # 本说明
├── LICENSE               # MIT
└── .gitignore            # 忽略日志、缓存、虚拟环境
```

## 快速开始（3 步）

### 第 1 步：准备环境

需要 Windows 10/11 + 可用的蓝牙 LE 适配器 + Python 3.10 及以上。在项目根目录执行：

```powershell
python -m pip install -r .\requirements.txt
```

依赖只有一个 `bleak`（Windows 上自动使用 WinRT 蓝牙后端）。

### 第 2 步：找到设备的 MAC 地址

任选一种方式：

- **Windows 设置**：`设置 → 蓝牙和其他设备 → 设备`，找到 `LYWSD02MMC`，在「设备属性」里看「MAC 地址」（形如 `AA:BB:CC:DD:EE:FF`）。如果列表里没有，先点「添加设备 → 蓝牙」扫描一次。
- **米家 App**：设备详情页 → 更多设置 → 关于 / 设备信息，查看蓝牙 MAC。
- **命令行扫描**：`python -c "import asyncio; from bleak import BleakScanner; asyncio.run(...)"` 或参考 `bleak` 的官方扫描示例，寻找名称为 `LYWSD02MMC` 的设备。

> 本项目不在代码里硬编码任何真实 MAC，运行时通过 `--mac` 或环境变量提供。

### 第 3 步：先验证，再启用

**强烈建议先跑一次验证模式**，亲手确认墨水屏时间确实被改写：

```powershell
python .\lywsd02mmc_clock.py --mac AA:BB:CC:DD:EE:FF --verify --hold-seconds 25 --console
```

执行过程：

1. 写入「当前时间 − 1 小时」，断开连接；
2. 日志提示 `step=observe`，此时看向温湿度计屏幕，应显示慢 1 小时的时间；
3. 等待 25 秒后重新连接，写回正确时间；
4. 日志出现 `result=ok ... battery=100` 即链路完全打通。

确认成功后，日常同步只需：

```powershell
python .\lywsd02mmc_clock.py --mac AA:BB:CC:DD:EE:FF --console
```

也可以用环境变量避免每次输入 MAC：

```powershell
$env:LYWSD02MMC_MAC = "AA:BB:CC:DD:EE:FF"
python .\lywsd02mmc_clock.py --console
```

## 图形界面操作（手动触发）

不想敲命令，有两种点一下就跑的方式。

### 方式 A：双击 `run-sync.bat`

1. **只需一次**：打开 PowerShell 或 cmd，把真实 MAC 写入用户环境变量（注意 `setx` 只对新打开的窗口生效，执行完关掉终端即可）：

   ```cmd
   setx LYWSD02MMC_MAC "AA:BB:CC:DD:EE:FF"
   ```

2. 之后**双击 `run-sync.bat`** 就会立即对时一次，窗口显示日志，按任意键关闭。
3. 若未设置环境变量，脚本会给出提示并暂停，不会写错设备。
4. 命令行下还可以转发参数，例如 `run-sync.bat --verify --hold-seconds 25`。

> `run-sync.bat` 是通用模板，**不包含任何 MAC 地址或本机路径**，可以安全放进公开仓库；真实 MAC 只留在你自己的环境变量中。

### 方式 B：在任务计划程序里点「运行」

按下一节建好每日任务后：

1. `Win + R` → 输入 `taskschd.msc` → 回车；
2. 左侧「任务计划程序库」选中 `LYWSD02MMC Clock Sync`；
3. 右侧「操作」栏点 **「运行」**，即刻手动触发一次；
4. 选中任务 → 下方「历史记录」标签可查看执行结果，或看 `clock_sync.log`。

也可以只建一个没有每日触发器的「仅手动」任务，之后再加每日触发，不必重建。

## 每日自动运行（Windows 任务计划）

打开 `taskschd.msc` → 「创建基本任务」：

1. **名称**：`LYWSD02MMC Clock Sync`
2. **触发器**：每天，例如 `09:30`
3. **操作**：启动程序
   - 程序/脚本：`python.exe` 的完整路径（可用 `where python` 查询）
   - 添加参数：
     ```
     "C:\path\to\lywsd02mmc-clock-sync\lywsd02mmc_clock.py" --mac AA:BB:CC:DD:EE:FF --log-file "C:\path\to\lywsd02mmc-clock-sync\clock_sync.log"
     ```
   - 起始位置：`C:\path\to\lywsd02mmc-clock-sync`
4. **条件**：勾选「唤醒计算机运行此任务」（笔记本休眠时也能自动补跑）
5. **常规**：选「只在用户登录时运行」，无需保存账户密码

等效命令行（请自行替换路径与 MAC）：

```cmd
schtasks /Create /TN "LYWSD02MMC Clock Sync" /TR "\"C:\path\to\python.exe\" \"C:\path\to\lywsd02mmc-clock-sync\lywsd02mmc_clock.py\" --mac AA:BB:CC:DD:EE:FF --log-file \"C:\path\to\lywsd02mmc-clock-sync\clock_sync.log\"" /SC DAILY /ST 09:30 /F
```

日志默认写到当前工作目录的 `clock_sync.log`，已被 `.gitignore` 忽略。

## 日志示例与参数说明

成功时：

```
2026-12-25 10:30:10,627 INFO mac=AA:BB:CC:DD:EE:FF result=ok utc=1798165773 tz=8 battery=100 elapsed=15.1s
```

失败时只记录警告/错误，不弹窗、不中断、退出码始终为 0：

```
2026-12-25 10:29:53,477 WARNING mac=AA:BB:CC:DD:EE:FF result=not_found stage=discover
2026-12-25 10:30:10,627 ERROR mac=AA:BB:CC:DD:EE:FF result=failed attempts=2
```

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `--mac` | 环境变量 `LYWSD02MMC_MAC` | 设备 MAC 地址，必填 |
| `--timezone` | `8` | 写入设备的时区偏移（小时，范围 -12 ~ 14） |
| `--timeout` | `30` | 扫描发现与连接超时（秒） |
| `--retries` | `1` | 首次失败后的额外尝试次数 |
| `--verify` | 关闭 | 写慢 1 小时 → 暂停 → 写回正确时间 |
| `--hold-seconds` | `20` | `--verify` 两次写入之间的停顿秒数 |
| `--offset-hours` | `0` | 手动写入 `当前时间 + N 小时` |
| `--no-battery` | 关闭 | 跳过电量读取 |
| `--log-file` | `clock_sync.log` | 日志文件路径 |
| `--console` | 关闭 | 同时把日志打印到控制台 |

## 常见问题

**Q：为什么第一次扫描提示 `not_found`，重试却成功了？**
A：这款墨水屏表的广播间隔偏长，Windows WinRT 后端又要求先扫描到设备才能发起 GATT 连接。默认超时 30 秒 + 1 次重试已覆盖大部分情况；若仍频繁失败，可适当增大 `--timeout`。

**Q：为什么不能直接用 MAC 连接，要先扫描？**
A：Windows WinRT 的 `BluetoothLEDevice.FromBluetoothAddressAsync` 依赖系统缓存的广播信息，未扫描到设备时直接按地址连接会报 `Device was not found`。脚本已封装「主动扫描 → 传入设备对象连接」流程。

**Q：手机米家 App 同时打开会怎样？**
A：BLE 外设同一时刻只接受一个中心连接。若米家 App 正在连接该设备，本次对时会失败并记日志，稍后重试或次日自动恢复即可。

**Q：会不会影响笔记本上的蓝牙耳机、键鼠？**
A：每次连接只持续几秒、每天一次，影响可忽略。若想彻底隔离，可另配独立 USB 蓝牙适配器并通过虚拟机/WSL2 直通使用。

**Q：能顺便读出温湿度吗？**
A：不能。温湿度走加密的 MiBeacon v5 Service Data（`0xFE95`），需要米家账号绑定的 16 字节 bindkey。本项目刻意不引入这条路径。

## 技术细节（实测于固件 2.0.1_0021）

服务 UUID：`ebe0ccb0-7a0a-4b0c-8a1a-6ff2997da3a6`

| 特征值 | 权限 | 数据格式 |
| --- | --- | --- |
| `ebe0ccb7-7a0a-4b0c-8a1a-6ff2997da3a6` | write / read | `uint32_le(UTC epoch) + int8(timezone_hours)`，共 5 字节 |
| `ebe0ccc4-7a0a-4b0c-8a1a-6ff2997da3a6` | read | 1 字节电量百分比 |

写入后会回读同一特征值校验 UTC 秒数与时区字节，不一致则记为失败并写日志。

## 隐私说明

仓库中不包含、且提交前已核查不存在以下内容：

- 真实设备 MAC 地址或序列号（示例统一为 `AA:BB:CC:DD:EE:FF`）
- 米家账号、token、bindkey、云端凭据
- 个人姓名、邮箱、本机用户名、绝对路径
- 运行日志文件（含你配置的 MAC，由 `.gitignore` 排除，**请勿自行上传**）

Git 提交使用 GitHub noreply 邮箱，不暴露个人邮箱地址。

## License

MIT，详见 [LICENSE](LICENSE)。
