# 外部文献 API 与密钥管理

## 存储和替换

唯一持久凭据来源是 GitHub Actions Secrets。**不得将真实值写入 Git 文件、.env、命令行参数、前端 VITE_* 变量、日志或测试夹具**。项目不保存明文或可解密密钥副本，也不把 Base64 或 SecretStr 称为加密。

在 [仓库 Secrets 设置](https://github.com/RickWashon/AstroPaperHub/settings/secrets/actions) 添加：

| GitHub Secret / 运行时环境变量 | 服务 | 认证方式 |
| --- | --- | --- |
| ADS_API_KEY | ADS | Authorization: Bearer |
| OPENALEX_API_KEY | OpenAlex | Authorization: Bearer |
| SEMANTIC_SCHOLAR_API_KEY | Semantic Scholar | x-api-key |

GitHub 负责 Secret 加密存储；客户端以 HTTPS/TLS 和证书验证传输。运行中的 HTTP 客户端必须在内存中使用实际密钥，SecretStr 仅保护常规 repr/JSON 显示，不是内存加密。更新同名 Secret 后，下一次任务读取新值；已运行进程需重启或重新加载配置。更换服务用 `APH_METADATA_PROVIDER=ads|openalex|semantic_scholar`，调用方统一使用 SearchRequest / SearchResult。

有 GitHub CLI 和适当仓库权限的操作者也可使用交互式 `gh secret set ADS_API_KEY --repo RickWashon/AstroPaperHub`，另外两个名称同理。不要使用 `--body` 把真实值放进命令行或 shell 历史。

## 使用范围

`backend/astropaperhub/providers.py` 封装三个官方固定 HTTPS 端点，只返回公共元数据摘要（来源 ID、标题、年份、原文 URL）。此阶段不做跨来源身份合并或写入 WorkVersion，也不替换 arXiv 的版本语义。无隐式 fallback、自动重试或跨服务发送查询；服务不可用时明确抛 ProviderError。

配置只从运行时环境读取，不读取现有数据库 `.env`。不允许通过任意 URL 改写目标站点，以免发送密钥到第三方。HTTP 重定向一律作为错误；密钥不进入 URL 查询参数。边界错误仅包含服务名、HTTP 状态/错误类型，不打印上游原始响应、请求头或异常链中可能反射的凭据。不要启用请求头、内存局部变量或调试器转储日志。

```python
from astropaperhub.providers import ProviderSettings, SearchRequest, search

# 由受控运行环境注入 Secret，不在 Python 源码中填写值。
result = search(SearchRequest(query="galaxy", limit=5), ProviderSettings())
```

## GitHub Actions

`.github/workflows/provider-probe.yml` 仅手动触发、仅接受 main 上的已评审代码；需要先将工作流合入默认分支，才会出现 Run workflow。选择一个来源，每次仅发送一次公开 galaxy 查询，且只有对应 Secret 注入查询步骤。安装依赖与普通 push/PR CI 不获取密钥，不执行 pull_request_target，不输出原始结果或上传凭据产物。

真实验证必须返回至少一篇记录才成功；缺失 Secret、401/403/429/503、网络或响应格式错误均非零退出。普通单元测试使用明确的合成凭据/响应，不证明真实 API 授权有效。

GitHub Secrets 不能作为可读回的服务器配置存储：GitHub 不会提供 Secret 明文下载接口。当前只接入 Actions 运行环境，未搭建服务器部署链路。今后部署时另行设计从受控工作流到目标进程的临时注入；不要通过产物、日志或拉取 Git 下载密钥。

## 本次状态

客户端和工作流已实现。当前连接的 GitHub 插件不支持 Secrets API，服务器没有可用 GitHub 写凭据，因此尚未创建这三个 Secret，未使用用户提供的真实值调用外部 API。由有权限的操作者在设置页面添加后，再合并并运行手动探测。密钥值未写入项目文件或 Git。

依据：[GitHub Secrets](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets)、[ADS API](https://github.com/adsabs/adsabs-dev-api)、[OpenAlex 认证](https://help.openalex.org/api/authentication/)、[Semantic Scholar 示例](https://api.semanticscholar.org/api-docs/snippets)。
