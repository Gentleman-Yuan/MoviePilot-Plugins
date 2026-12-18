# MoviePilot-Plugins

[MoviePilot](https://github.com/jxxghp/MoviePilot) 第三方插件仓库，面向 MoviePilot V3 维护。

插件的配置和使用步骤，见各自目录下的 README。

## 安装

在 MoviePilot「插件 → 插件市场 → 插件市场设置」里加入本仓库地址，同步后搜索插件名安装：

```text
https://github.com/amufeng/MoviePilot-Plugins
```

也可以用环境变量 `PLUGIN_MARKET` 配置，多个仓库地址用英文逗号分隔。

## 插件列表

| 图标 | 插件 | 版本 | 说明 |
| --- | --- | --- | --- |
| <img src="icons/raccoonadult.png" width="48" alt="浣熊成人刮削增强版"> | [浣熊成人刮削增强版](plugins.v3/raccoonadult/README.md) | v0.3.23 | 多源刮削：启用 MetaTube 时优先、JavDB / ThePornDB 备用；未配置凭据的备用源不能启用且启用开关会回滚关闭，JavDB 登录令牌由系统自动获取并保存；设置保存失败保留草稿、成功才关闭，清空凭据重输不会静默停用；失败条目可定向或批量重试，运行中不重置退避；封面刷新即时更新、瞬时失败自动重试；工作台支持按下载目录折叠文件夹查看刮削情况，默认收起、按需加载封面；旧绑定残留自动归回当前目录，无记录的媒体库产物只读盘点、不计成功，磁盘产物不能恢复成正常刮削记录，可确认后整个目录移入恢复区，或二次确认后永久删除明确选中的残留目录；支持 Emby 多版本、旧分集无损升级、多源历史去重；所有来源统一清洗并翻译简介，普通巡检自动补全并回写 NFO |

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

作者：feng & Muse · GPL-3.0，见 [LICENSE](LICENSE)。

## 相关链接

- [MoviePilot](https://github.com/jxxghp/MoviePilot)
- [MoviePilot 官方插件仓库](https://github.com/jxxghp/MoviePilot-Plugins)
