内置订阅（个人包专用）

把订阅链接写进本目录的 default-subscription.txt（一行一个链接，
# 开头是注释），结构如下：

  SnowMiu\
    SnowMiu.exe
    core\mihomo.exe
    data\default-subscription.txt   <- 你的订阅链接放这里

首次启动且本地还没有订阅时，应用会自动导入这个链接，之后链接只存
本机设置（%APPDATA%\AuroraProxy），界面和日志里打码显示。已有订阅
时不会重复导入，也不会覆盖你手动改的；导入过一次后删掉订阅，
下次启动也不会自己加回来。

安全提醒：订阅链接含 token，等于你的账号凭证。带
default-subscription.txt 的个人包不要外传、不要上传公开仓库、
不要发到群里。公开构建只带本说明，不含任何真实链接。
