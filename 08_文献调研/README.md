# 文献调研：三个理论工具

12 篇文献，最终只有三个工具真正进入了论证链。

## 工具一：可观测性缺口

所有证明"先调查再执行有效"的研究，环境都是**部分可观测**的：

- WESE — `arxiv.org/abs/2404.07456`
- Fact-Augmented Lookahead Planning — `arxiv.org/abs/2506.09171`
- Exploratory RAP

由此得到本项目的核心公式：

```
调查收益 ∝ (语料量 / 有效上下文容量) − 1
```

**比值 < 1 时，调查只是把同一池子里的信息重新分配，不产生新信息，因此无效。** 这条公式直接解释了实验四：单文档组（比值 ≈0.3）七臂全废；跨文档组（比值 ≈2.7）C1 才有显著增益。

## 工具二：复杂度本身在制造错误

**Demystifying LLM-Based Software Engineering Agents**（FSE 2025，UIUC，DOI `10.1145/3715754`）证明：复杂 agent 架构打不过 Agentless 三步流水线。

这解释了为什么我们那些多阶段、多工序、多表格的臂全部无效——**工序本身就是错误来源**，不是能力来源。

## 工具三：SECI 模型

野中郁次郎的知识转化模型。寻乌调查的价值在 **Socialization（访谈）** 与 **Externalization（写成报告）** 两步；AI 做抽取时，这两步的前提都不存在（没有可访谈的对象、报告也不是给组织用的）。

这条把我们和"AI 能学会寻乌调查"的乐观说法区分开了。

## 其他被引用但未进入主干的研究

ExpeL（`arxiv.org/pdf/2308.10144`）、Reflexion（NeurIPS 2023）、ICAL（`arxiv.org/pdf/2406.14596`）、Experiential Co-Learning（ACL 2024）、ExpNote（EMNLP 2023 Findings）、Context Engineering Survey（`arxiv.org/pdf/2507.13334`）、ReWOO（`arxiv.org/pdf/2305.18323`）、RepoMaster、RepoGraph、ACE。

## 文件

`文献调研_调查方法与AI_20261129.md`（16.7 KB）：12 篇文献札记 + 缺口公式推导 + SECI + 论文结构建议。
