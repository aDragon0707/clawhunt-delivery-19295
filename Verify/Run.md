# Windows 复验

使用 x64 Windows、Ruby 3.3.14、Bundler 2.5.22 和 Python 3.11 或更高版本。先在 Reference 下安装锁定依赖，随后回仓库根目录运行。

~~~powershell
Push-Location Reference
bundle _2.5.22_ install
Pop-Location
python -B -X utf8 Verify/ci.py --logs (Join-Path $env:TEMP ([guid]::NewGuid().ToString()))
~~~

验收脚本只访问临时副本。每个场景独立建库、播种并启动一个 127.0.0.1 服务。两套答案各用自己的 Ruby 代码。Starter 在两个干净副本上分别验证只读能力及预期失败，只有缺少指定的历史接口并返回 404 才算有效负例，启动失败或 500 不算通过。服务器由脚本主动停止，命令记录中的 stoppedByHarness 标识这种退出。

每套答案使用 check.py 和该实例的 test.sqlite3 完整复验。包含整批状态、精确审计、CSRF、并发登记、竞争输家重放、短锁等待、长锁超时、回滚及重试。test_verifier.py 用一组正确的模拟服务和两个错误审计样本单独检查验证器。

同仓 ci/evan-patch- 开头分支向 main 提交 PR 时触发复验。仅适用于公开原仓的标准 Windows runner。流程不需要额外 secrets，不保留 checkout 凭据，不提交更改。原始命令输出、标准错误、退出状态和 summary.json 作为 artifact 保留三天。下载后应检查完整场景数及逐项结果，禁止将跳过的工作或旧 Evidence 视为本次签核。
