# MoviePilot-Plugins

[MoviePilot](https://github.com/jxxghp/MoviePilot) 第三方插件仓库，面向 MoviePilot V3 维护。

插件的配置和使用步骤，见各自目录下的 README。

## 安装

在 MoviePilot「插件 → 插件市场 → 插件市场设置」里加入本仓库地址，同步后搜索插件名安装：

```text
https://github.com/Gentleman-Yuan/MoviePilot-Plugins
```

也可以用环境变量 `PLUGIN_MARKET` 配置，多个仓库地址用英文逗号分隔。

## 插件列表

| 图标 | 插件 | 版本 | 说明 |
| --- | --- | --- | --- |
| <img src="icons/raccoonadult.png" width="48" alt="浣熊成人刮削增强版"> | [浣熊成人刮削增强版](plugins.v3/raccoonadult/README.md) | v0.3.33 | 多源刮削：启用 MetaTube 时优先、JavDB / ThePornDB 备用；官方封面经书脊与正脸校验后为横图裁出清晰竖版海报，保留完整 backdrop，无可靠证据保持原图；标题、简介、演员名与标签统一中文化，手动搜索候选卡中文详情只读、失败保留原文；下载目录仅新增视频事件触发自动整理，运行中可排队删除、重试与重新匹配；工作台支持缺失文件提示与待选择流程；补全 1Pondo、91 系列及制作商番号识别，JavDB 手动令牌仅用于请求头；修复同版本重打包导致旧资源入口缓存的问题；强制覆盖时从缓存补齐稀疏/失败来源，多源标签合并、不冲掉完整演员与简介；支持 Emby 多版本、旧分集无损升级、多源历史去重、安全写入 NFO、残留目录移入恢复区或二次确认后永久删除 |

## 仓库结构

```text
MoviePilot-Plugins/
├── plugins.v3/        # V3 插件源码，一个插件一个目录，各自带 README
├── package.v3.json    # V3 插件市场索引
├── icons/             # 插件图标
└── LICENSE            # GPL-3.0
```

MoviePilot 按自身版本读取对应的插件索引。插件市场只读取仓库 `main` 分支。

## 作者与许可

作者：Gentleman-Yuan（基于 amufeng、Muse 与 feng 的 RaccoonAdult 继续增强维护）· GPL-3.0，见 [LICENSE](LICENSE)。

## 相关链接

- [MoviePilot](https://github.com/jxxghp/MoviePilot)
- [MoviePilot 官方插件仓库](https://github.com/jxxghp/MoviePilot-Plugins)
