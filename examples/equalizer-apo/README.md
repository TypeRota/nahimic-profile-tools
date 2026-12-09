# Apex Legends 耳机音效对照包 v2

适用于使用 x64 Equalizer APO 的 Windows 11 立体声播放设备。建议先比较参考组和纯 EQ，再决定是否试压缩。原来还在用 v1 的话，先退出播放，再用这份完整的 `miprota-apex` 文件夹替换旧包里的同名文件。

| 试听配置 | 作用 |
| --- | --- |
| `00-reference.txt` | 共用的 −13 dB 前级，供其他三组对照 |
| `01-fps-eq.txt` | Nahimic FPS Competition 的十段增益，用钟形滤波近似 |
| `02-dynamics.txt` | 独立立体声压缩，供比较枪声峰值，需要 ReaComp |
| `03-fps-eq-dynamics.txt` | 先做 EQ，再做相同的压缩，需要 ReaComp |

## 安装纯 EQ

1. 在 Windows「设置 → 系统 → 声音 → 输出」里记下实际出声的设备名称。3.5 mm 接主板时，名称通常显示声卡的扬声器或耳机。安装 [Equalizer APO 1.4.2 x64](https://sourceforge.net/projects/equalizerapo/files/1.4.2/)，在 **Device Selector** 里勾选这个播放设备，保持安装工具的默认效果设置，按提示重启。
2. 如下载的是仓库 ZIP，先解压并打开 `examples/equalizer-apo`。把整个 `miprota-apex` 文件夹复制到 Equalizer APO 的 `config` 目录。默认目录是 `C:\Program Files\EqualizerAPO\config`。复制后在这个目录里应同时看见 `config.txt` 与 `miprota-apex`。文件夹只套一层。
3. 把原来的 `config.txt` 复制到桌面，保留该副本。打开资源管理器的「查看 → 显示 → 文件扩展名」，确认副本的文件名确实是 `config.txt`。
4. 从开始菜单用管理员身份打开「记事本」。用「文件 → 打开」，把文件类型切到「所有文件」，打开 **config 目录里的** `config.txt`。将内容临时替换为下面一行，再保存。桌面副本用于恢复。

   ```text
   Include: miprota-apex/00-reference.txt
   ```

5. 低音量播放熟悉的音频。和备份配置相比，参考组可能已经明显变小。要单独确认链路，可以在这一行前加 `#` 保存，再去掉 `#` 保存。恢复这一行时如果声音明显降低，说明 Equalizer APO 已加载。若两次都没变化，请先检查 Windows 当前输出、该设备的「音频增强」是否启用，以及 Device Selector 是否为播放端点安装了混音后处理。
6. 把文件名换成 `01-fps-eq.txt` 保存，即可试听纯 EQ。以后每次都只换这一行的文件名。

## 加装压缩

从 [Cockos 下载 ReaPlugs 2.36 64-bit](https://www.reaper.fm/reaplugs/)。运行安装器时记下安装目录，在里面找到 `reacomp-standalone.dll`，复制到 Equalizer APO 目录下的 `VSTPlugins`，默认是 `C:\Program Files\EqualizerAPO\VSTPlugins`。目录不存在时可以新建。配置里的相对 DLL 名称会从该目录读取。

把 `config.txt` 中的文件名换成 `02-dynamics.txt` 或 `03-fps-eq-dynamics.txt`。若较响的声音仍听不出变化，可从 Configuration Editor 打开相应的压缩条目，确认显示 ReaComp 和其参数。插件加载失败时请回到纯 EQ，检查 DLL 的位置和位数。

## 对照和恢复

先记下《Apex Legends》是否启用了 **Focused**。试玩时保持同一游戏混音，关闭其他耳机空间效果或 EQ，使用同一段录音或同一训练场路线。先比较 `00` 与 `01`，再用 `00` 与 `02` 比较压缩，最后试听 `03`。从低音量开始，尽量在相近的听感响度下切换。 [EA 的混音说明](https://www.ea.com/games/apex-legends/apex-legends/news/showdown-audio-update)

可以按这一行回报：使用的游戏混音、最清楚的一组、最柔和的一组、开枪同时能否听清脚步、刺耳的是自己还是敌人的枪。

恢复时，把桌面备份的 `config.txt` 复制回 `config` 目录并替换试听文件。再次播放熟悉的音频，确认原来的响度和效果已恢复。若这次才安装 Equalizer APO，也可以用其设备工具取消勾选该端点并按提示重启。

## 参数来源

十段增益来自联想样本的 FPS Competition。钟形滤波宽度及 −13 dB 前级由本测试选择。压缩取影视样本的 50 ms 释放时间为参考，−34 dB 阈值、1.5:1 比率、3 ms 起始时间和宽带检测是试听近似。配置在 Equalizer APO 1.4.2 与 ReaComp 下通过 44.1、48、96 kHz 离线渲染。实际 Windows 端点和游戏听感需按上面的步骤验收。 [原始 FPS Competition](https://github.com/QuantumDev-CERN/Reverse_Engineering_Nahimic/blob/e956c88f2ab7d19669748a99db23019e1356f27f/MORE%20CONTENT/A-Volute.Nahimic_1.10.11.0_x64__w2gh52qy24etm_ProgramFiles_WindowsAPPS/Settings/v1/EQPresets/Gaming/OriginalSettings/FPS%20Competition.json)
