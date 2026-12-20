# SpecHarness

[English](README.md) | 简体中文

SpecHarness 是一个开源的本地 AI 编程工作台。接入自己的模型 API 后，小模型负责起草代码，大模型按需审核或接手复杂步骤。

独立验收 Agent 会根据需求设计测试。修复缺陷时，你可以在交付报告里看到哪些用例复现了问题、修复后是否通过，以及哪些需求还缺少验证。

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="assets/zh-CN/specharness-replay.png">
  <img alt="离线回放展示读取测试、审核并修正 triple(n)、运行测试和检查交付" src="assets/zh-CN/specharness-demo.webp" width="100%">
</picture>

*离线演示中，大模型保留了 `double(n)`，只把 `triple(n)` 的乘数从 2 改成 3。*

## 快速开始

安装 [uv](https://docs.astral.sh/uv/)，从源码启动最新版工作台。

```sh
git clone https://github.com/lcxyalcx/SpecHarness.git
cd SpecHarness
uv sync --locked --python 3.11
uv run --locked specharness
```

打开[本地工作台](http://127.0.0.1:18765/)，切换到中文，选择 **对话 → 离线演示**。无需 API 密钥。

## 接入本地项目

在 **模型配置** 中连接两个兼容 Chat Completions 的模型。新建对话，点击 **绑定项目**，选择可信目录并描述任务。在 **产出 → 验收** 中查看交付报告。

运行测试会在本机执行项目代码。模型服务商可能收到提示词、文件内容和工具结果，并收取费用。

## 文档

- [使用指南](docs/specharness.md) — 模型配置、项目权限、命令行与 API
- [工作台图解](docs/tour.zh-CN.md) — 从模型路由到修复前后对照
- [50 个工程任务的离线评测](docs/engineering-study.md) — 对比四种验收策略

## 许可证

[MIT](LICENSE) · [第三方声明](NOTICE)
