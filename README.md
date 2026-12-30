# 19295 · 来料抽样

任务是在既有列表加入实检登记、服务端判定、历史审计，保留批次与状态筛选。最少样本为数量的 5% 向上取整，至少 5 件且不超过整批。实检须介于最少样本和总数之间，不良数在 0 到实检数之间，字段只接收十进制非负整数。实检不良率不超过 2% 放行，否则隔离。一次性登记，批次状态与唯一审计记录同一事务提交。端口 4295。

GET /data 支持 code、state 精确过滤。POST /lots/:code/examine 接收 checked、faults、version。成功 200，字段错误 422，旧版本或重复提交 409，未知批次 404。GET /history 按提交顺序给出批号、实检、不良和结果。表单提交重定向回列表，JSON 调用携带首页 CSRF 令牌。


## 启动与复验

AC1 见 Original.md、Starter、Reference 及 Verify/check.py。两个 workspace 为独立 Rails 单体，起始版保留数据库、种子、列表与查询，参考版增加业务写入，无外部服务。数据为构造样本。每次验收从新副本执行，避免重用已写过的 SQLite 文件。
AC2 使用 Windows x64 Ruby 3.3.14、Bundler 2.5.22 和锁定的 Rails 7.2 组件。在目标目录执行 bundle check，缺少依赖时使用 bundle install，再执行 ruby bin/setup 和 ruby bin/server。仅绑定 127.0.0.1，本机开发模式会话密钥每次启动随机生成。页面写入含 CSRF 校验。端口由 PORT 指定。
AC3 / AC4 在另一个终端执行 python Verify/check.py 端口号。初始工程仅加 --baseline 检查已有功能，全量测试必须失败。验证器通过公开 HTTP 契约和结果回读验收，不依赖具体实现类或源码字样。八次本地读取 8 秒为冒烟阈值，无生产负载保证。验收程序的契约边界、正反例拦截与双实现兼容性已完成研发团队代码复核，详见 `ACCEPTANCE_REVIEW.md`。数据写入会影响本机样本，验证只对专门的测试副本执行。
**补充复验与并发/锁注入检查**：在全新的 Reference 工作副本启动服务后，从仓库根目录执行 `python Verify/check.py 4295 --sqlite-db Reference/storage/local.sqlite3`；Alternative 使用自己的空白数据库及对应路径，不能复用 Reference 已写入的数据库。会检查完整批次快照与审计字段、非法请求无副作用、并发登记冲突及重放；指定数据库路径才执行 SQLite 真实短锁/超时/释放后重试；6000ms 与 503 是此处 Reference/Alternative 的专项复验，不属于通用 AC4 的具体实现限制。省略数据库参数则明确跳过锁注入。Starter 使用 `python Verify/check.py 4295 --baseline` 验证已有读功能，另在干净副本跑全量必须失败。必须确保端口与指定数据库属于同一个隔离测试实例，不能指向生产数据。

AC5 来源见 Rights.md 和依赖清单。未集成外部账号、生产凭据或第三方云服务。