# ADR-002 对话引擎隔离
锁定 Windows x64 0.180.0 主程序和 SHA-256，排除同包语音、搜索、代码执行和沙箱辅助进程。Windows 实测从单独目录只放主程序即可运行示例。首次试验出现上级 AGENTS.md 与路径进入输入的问题。已将 project_doc_max_bytes 设为零，保留原断言通过。模拟服务检查结果见 docs/tasks/engine-smoke.txt。隔离的测试用户目录仅用于检测意外写入。

应用使用独立工作目录、最小环境、回环网关，校验一级和嵌套工具。发现非法配置或未登记工具直接中止，不能把告警当作启动成功。项目数据库负责版本与续接。引擎 API 使用 experimentalApi，升级需复测 thread/start、resume、fork、revert，turn/start、steer、interrupt 与消息转译，补做 RB-Dialog。模拟服务不代表真实云端或抓包验收。
