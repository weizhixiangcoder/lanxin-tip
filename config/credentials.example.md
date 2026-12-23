# 蓝信凭据

首次运行安装程序时，根据终端提示输入即可。不要在本文件中填写真实值。

无人值守安装时，在项目以外准备一个权限为 700 的目录，在其中放置两个权限为 600 的纯文本文件，每个文件只含一行。下表中的值仅用于说明格式。

| 文件 | 示例值 |
|---|---|
| webhook | `https://example.invalid/open/apigw/v1/bot/hook/messages/create?hook_token=YOUR_TOKEN` |
| secret | `YOUR_SIGNING_SECRET` |

这两个值必须来自同一个蓝信 Webhook 机器人。开启加签和自定义关键词“提醒”，并保存设置。关键词是两个汉字，不包含引号。若还启用了 IP 白名单，运行主机的网络出口也要符合规则。程序使用 HTTPS 和加签，不获取关联应用的 app_token。
