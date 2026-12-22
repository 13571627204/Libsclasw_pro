# 电商 API

配置文件页面的“模型配置”中，图片转述提示词下方提供 JustOneAPI、TikHub 和 TikAPI 密钥输入框。点击“加密保存密钥”立即独立保存。密钥是服务级配置，对所有配置文件生效。普通配置保存按钮继续处理原有模型及提示词。

密钥留空保留原值。清除按钮删除对应密钥。接口不返回明文密钥，不使用浏览器本地存储。

## 数据存储

密钥以 Fernet 认证加密格式存放于 AstrBot 数据目录的 `commerce_api/config.json`。独立加密文件为 `commerce_api/.credential-key`，两个文件均使用 0600 权限。备份和恢复时需同时保留。文件无法解密时操作失败，避免覆盖原配置。同一服务进程的配置写入加锁并原子替换。

JustOneAPI 密钥用于抖音、小红书、淘宝/天猫和京东竞品采集及商品查询。TikHub 密钥用于深度社交采集和 opencli 失败后的补采，也可继续从 `TIKHUB_API_KEY` 环境变量或 `.env` 读取。TikAPI 密钥独立加密保存，当前未接入业务接口，不会发送给 JustOneAPI 或 TikHub。

## 后端商品查询接口

商品查询独立页面及侧栏入口已移除，原 `/commerce-api` 页面地址跳转到配置文件页面 `/config`。密钥配置及后端接口保留。

后端查询使用已保存的 Just API 密钥。所有请求由后端发往 `https://api.justoneapi.com`，以 `token` 查询参数鉴权，独立商品查询超时为 120 秒。初采或补采时如果淘宝搜索 V2 返回业务码 301，本轮淘宝搜索会切换到 V1，可能产生额外调用。鉴权、余额、配额或限流错误不会触发切换。

| 平台 | 功能 | 方法与路径 | 参数 |
| --- | --- | --- | --- |
| 淘宝/天猫 | 商品搜索 V2 | GET `/api/taobao/search-item-list/v2` | `keyword`, `page` |
| 淘宝/天猫 | 补采备用搜索 V1 | GET /api/taobao/search-item-list/v1 | keyword, page |
| 淘宝/天猫 | 商品详情 V2 | GET `/api/taobao/get-item-detail/v2` | `itemId` |
| 淘宝/天猫 | 商品评价 V3 | GET `/api/taobao/get-item-comment/v3` | `itemId`, `page`, `orderType` |
| 淘宝/天猫 | 商品问答 V1 | GET `/api/taobao/get-social-feed/v1` | `itemId`, `page` |
| 淘宝/天猫 | 商品销量 V1 | GET `/api/taobao/get-item-sale/v1` | `itemId` |
| 京东 | 商品搜索 V1 | GET `/api/jd/search-item-list/v1` | `keyword`, `page` |
| 京东 | 商品详情 V3 | GET `/api/jd/get-item-detail/v3` | `itemId` |
| 京东 | 商品价格 V2 | GET `/api/jd/get-item-price/v2` | `itemIds` |
| 京东 | 商品评论 V1 | GET `/api/jd/get-item-comments/v1` | `itemId`, `page` |

淘宝/天猫搜索 V2 不提供仅天猫筛选参数。京东价格查询支持 1 至 10 个数字 ID，以英文逗号分隔。淘宝评价支持 `feedbackdate` 和 `general` 排序。

本项目接口为 `GET /api/v1/commerce-api/config`、`PUT /api/v1/commerce-api/config` 和 `POST /api/v1/commerce-api/query`。密钥读取状态与写入要求仪表盘登录，商品查询要求 `data` 权限。

查询请求示例

```json
{
  "platform": "jd",
  "action": "price",
  "params": {"itemIds": "123,456"}
}
```

查询仅在上游 `code` 为 0 时成功。上游鉴权、配额、余额、参数、网络和超时错误转换为安全提示，响应中的密钥字段及密钥内容脱敏。

接口核对来源为 JustOne 官方开发文档 `https://docs.justoneapi.com/zh/` 下的各接口 Markdown 和 OpenAPI 定义，核对日期为 2026-12-18。京东详情按请求选用 V3，淘宝详情选用 V2，京东价格采用文档公开的 V2。

## 竞品采集与来源快照

JustOneAPI 在同一次扫描内复用连接。所选平台并行采集，每次扫描最多同时请求 6 次，单平台最多并发 4 次。分页按顺序执行，详情、评论、销量可同时获取。京东每批查询最多 10 个商品的价格，按商品编号匹配。单请求限时 45 秒，采集限时 270 秒，达到时限后保留已获取的样本并提示。采集记录中的耗时不含后续模型分析。

社交、电商列表及分析报告中的来源可在项目内查看采集快照，不需要登录外部平台。快照使用已保存的正文、互动、价格、规格和同平台关联评论，可能有截断。打开平台原页时仍需遵守该平台的登录和访问要求。

## 竞品补采和价格带

竞品扫描的电商采集只展示商品和买家评论。初采和补采均不调用淘宝商品问答接口。历史问答保留原始引用，排除在电商列表、样本统计和新分析之外。独立商品查询接口保持兼容。

填写补采参数后可以修改平台、关键词和数量。一键补采按表单提交，价格带的专用按钮只采淘宝和京东。新增样本或更新商品后旧分析失效。重新分析成功后记录本次补采完成。未更新时保留原报告。

按平台和商品编号合并商品，保留原引用。价格统计只纳入有有效报价的商品，每件商品取一条。淘宝优先使用商品详情和匹配的在售规格，区间报价先匹配展示价，否则取最低在售报价。京东按商品编号匹配价格接口记录。项目历史回包中，京东价格接口的整数价格与同一编号详情元价相差 100 倍，按分换算后展示。缺少报价时保留商品记录并排除出价格统计。不同包装的展示价不等同于单位成本。

分析按平台和内容类型轮流取样。模型分析遗漏的平台使用标有“样本参考”的结构建议，处方药跳过此补充步骤。

## 验证

```sh
.venv/bin/python -m pytest tests/test_commerce_api.py -q
cd dashboard
npm run typecheck
```

后端测试使用本地 MockTransport，不发送付费请求。真实账户连通性与返回数据需配置有效 Just API 密钥后核验。
