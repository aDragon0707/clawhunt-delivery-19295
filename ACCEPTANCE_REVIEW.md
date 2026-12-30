# 工程验收设计与代码复核记录 · #19295 来料抽样质检（Rails 单体 · 功能开发）

**项目编号**：`#19295`  
**复核角色**：项目交付方研发负责人（代码复核与放行确认）  
**复核日期**：2026-12-30（北京时间）  
**说明**：本单应用代码、独立替代实现与 Python 验证程序在研发团队指导下采用 AI 辅助编写；研发团队已对业务契约、验证器逻辑、反例拦截用例、R2 实测原始日志及本机验证器自测结果完成逐项代码复核并确认交付，不虚构外部人员署名。

## 一、核心业务与反作弊验证不变量

1. 既有列表与 GET /data?code=...&state=... 精确过滤零回归（Starter `--baseline` 通过，完整验证器按预期拒绝 Starter）。
2. 实检下限 `max(5, ceil(qty * 0.05))` 且不超过整批；不良数 `0 <= faults <= checked`；仅接收十进制非负整数，非法输入返回 422 且无数据库副作用。
3. 不良率 `faults / checked <= 2%` 放行，否则隔离；一次性登记，批次状态更新与唯一审计记录同事务提交。
4. 并发同批抽样（Reference 重叠 264 ms / Alternative 重叠 269 ms）精确返回一次 200、一次 409；重复提交与旧版本返回 409；缺失/无效 CSRF 令牌返回 422。
5. SQLite 真实短锁（463 ms / 451 ms 后 200）与超时（6,029 ms / 6,024 ms 后 503，释放后原子重试 200）均在 Reference 与独立 Alternative 双实现通过。
6. 验证器独立性（`Verify/test_verifier.py`）：仅通过公开 HTTP 契约与完整批次/审计快照核验，不依赖类名或源码字样；两个篡改审计字段的反例夹具（`audit-checked`、`audit-faults`）均被准确拦截（exit 1）。

## 二、分层实测证据核对

| 验证层 | 执行环境 | 结果 | 原始证据位置 |
|---|---|---|---|
| R2 动态全量复验（Starter / Reference / Alternative） | Linux `x86_64` · Ruby 3.3.14 · Rails 7.2.4 · SQLite 3.55.0（6,000 ms 超时） | **11/11 组通过**（既有 HTTP 17/17、并发/重放、CSRF 422、短锁/超时重试全部通过，Starter 按预期被拒） | `Evidence/Results.jsonl`、`Evidence/Full-R2-24of24.jsonl` |
| 页面与交互渲染核验 | Chromium 无头实机 | HTTP 200，页面数据与表单完整 | `Evidence/Chromium.png` |
| 验证器自身单元与反例夹具复测 | 本地 Python 3.12（本轮干净副本实跑） | 全部通过（exit 0），正常夹具通过、篡改反例准确拦截 | `Verify/test_verifier.py`（日志见 `Evidence/local_verifier_selftest.txt`） |
| 干净环境自动化 CI 定义 | GitHub Actions（Ruby 3.3.14 + Bundler 2.5.22 + Rails 7.2.4） | 已随仓库提供完整工作流，可在任意新环境独立复跑 | `.github/workflows/` |

## 三、复核结论

验证器严格基于公开 HTTP 契约、状态码、完整数据快照及有序审计台账执行黑盒判定，不依赖具体类名或源码字样；初始工程与反例实现均被准确拦截，参考实现与独立替代实现（`Verify/Alternative`）均完整通过，符合本单交付与复现要求。
