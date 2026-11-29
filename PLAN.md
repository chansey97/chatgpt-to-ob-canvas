# chatgpt-to-ob-canvas 设计与实现计划

实现一个本地 Python 命令行工具。工具读取 ChatGPT Exporter 导出包，为每个 Conversation 建立对话树，合并公共历史，再生成可在 Obsidian 中阅读的 Canvas。

## 1. 目标与范围

- 输入采用 ChatGPT Exporter 的 OpenAI Official Format / JSON ZIP，图片选择保存为独立文件。
  - ChatGPT Exporter 源码见：`references/chatgpt-exporter-userscript-v2.38.3`

- 一次接收一个 ZIP，或该 ZIP 的解压目录。一个输入包可以包含多个 JSON 文件。
- 生成 Obsidian Canvas
  - 合并后的每棵树有一张 Root 入口卡。每个 Request 和每个 Reply 各占一张卡片
  - 卡片按对话树中的父子关系连线。已确认的 Edit、Retry 和 Branch 标在对应连线上
  - 卡片默认显示的正文接近 chatgpt.com 的阅读顺序
- 程序离线运行，只处理包内已有资源。内嵌 data URI 转文件和增量更新已有 Canvas 不在本次范围内。

## 2. 术语

| 术语 | 含义 |
| --- | --- |
| Conversation | ChatGPT 中具有独立 conversation_id 的聊天 |
| Message | `mapping` 中非空的 `entry["message"]`，包括用户输入、回复片段、工具调用、工具结果及上下文记录 |
| 来源 | 输入包中提供某条 Message 副本的 Conversation，以 Conversation ID 标识。同一 Message 可以有多个来源。Request 和 Reply 的来源由 `node.messages` 的键表示。Root 在 `conversation_ids` 中保存参与合并的全部 Conversation ID |
| 显式 Message | 生成 Obsidian Canvas 后，能在 Markdown 中直接阅读的 Message，如用户提问、公开回复或交付给用户的图片 |
| 隐式 Message | 生成 Obsidian Canvas 后，在 Markdown 中默认折叠的 Message，如思考、工具过程和上下文 |
| User Message | 属性 `author.role == "user"` 的 Message |
| Conversation tree（对话树） | 以一个逻辑 Root 为根，其余节点为 Request 或 Reply 的树。父节点通过 `Node.children` 引用子节点。每个 Conversation 对应一棵本地对话树 |
| Node | Root、Request 和 Reply 的公共基类。`children` 直接引用子节点。节点身份由 Python 对象本身表示 |
| Root | 对话树的结构根，在 Canvas 上显示为 `Conversation root`。它的子节点是各条路径上的首个 Request |
| Request | 由一条 User Message 构成。匹配依据是该 Message 的原始 ID |
| Reply | 由一条或多条连续的非 User Message 构成。匹配依据是公共成员 Message ID |
| Card（Canvas 卡片） | 合并后的一个 Root、Request 或 Reply 在 Canvas 上的表示。每张 Card 通过自己的 `children` 引用子卡片 |
| 公共历史 | 多个 Conversation 共同继承的 Message。不同副本可能缺少隐式 Message 或 Edit、Retry 旁支 |
| Branch | ChatGPT 支持的操作。从一条 Message 处创建另一个 Conversation，随后独立继续 |
| Edit | ChatGPT 支持的操作。修改已发送的 User Message，在同一 Conversation 中产生新的 Request 版本 |
| Retry | ChatGPT 支持的操作。为同一输入重新生成 Reply，在同一 Conversation 中形成其他 Reply 版本 |

每个 Conversation 有一个 Root。一个 Root 可以有多个起始 Request，一个 Request 可以有多个 Reply，一个 Reply 也可以有多个 Request。

## 3. 安装、使用与文件约定

### 3.1 Python 项目

使用 Python 3.11+、`src/` 布局和 `setuptools`。运行时使用 Python 标准库。包名为 `chatgpt_to_ob_canvas`，命令名为 `chatgpt-to-ob-canvas`。

```text
./
├── pyproject.toml
├── README.md
└── src/chatgpt_to_ob_canvas/
    ├── __init__.py
    ├── __main__.py
    ├── cli.py
    ├── pipeline.py
    ├── model.py
    ├── assets.py
    ├── diagnostics.py
    ├── phase_load.py
    ├── phase_build_turns.py
    ├── phase_merge.py
    ├── phase_operations.py
    ├── phase_render.py
    ├── phase_layout.py
    ├── phase_canvas.py
    └── phase_write.py
```

`cli.py` 解析参数。

`pipeline.py` 依次调用各阶段的函数。

`model.py` 定义第 5.2 节的对话树节点 `Root`、`Request`、`Reply` 和第 5.5 节的卡片类型 `Card`。

`assets.py` 负责定位和读取包内资源。

Windows 下可使用已有的 `.venv`。首次创建环境、安装和运行的命令如下。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m chatgpt_to_ob_canvas export.zip -o output
```

Linux/macOS 使用 `.venv/bin/python`。激活虚拟环境后，可以直接使用 `chatgpt-to-ob-canvas`。

### 3.2 命令行接口

```text
chatgpt-to-ob-canvas INPUT [-o OUTPUT] [--mode {text,file}] [--vault-prefix PATH] [--write-log]
```

| 参数 | 默认值 | 含义 |
| --- | --- | --- |
| `INPUT` | 必填 | 单个导出 ZIP 或其解压目录 |
| `-o, --output` | `output` | 新建或空输出目录 |
| `--mode` | `text` | `text` 将 Markdown 嵌入 Canvas，`file` 为每张卡片生成独立 Markdown 文件 |
| `--vault-prefix` | 空字符串 | File Mode 的 Canvas `file` 字段使用此前缀，指向输出目录在 Vault 内的位置 |
| `--write-log` | 关闭 | 成功导出时在 Canvas 旁保存警告日志，两种模式均可使用 |

提供 `--help` 和 `--version`。相对输入、输出路径以进程工作目录为基准。`vault_prefix` 使用 Vault 内的相对路径，内部统一为 `/`。

命令行帮助、警告、错误和卡片中由工具添加的提示使用英文。聊天正文、标题和附件名保留原文。

```console
chatgpt-to-ob-canvas export.zip -o output-text
chatgpt-to-ob-canvas extracted-directory -o output-file --mode file --vault-prefix Imports/ChatGPT
```

### 3.3 输出目录

```text
output/
├── chatgpt-to-ob-canvas.canvas
├── chatgpt-to-ob-canvas.log         # 仅在指定 --write-log 时生成
├── root-<conversation-id>.md        # 仅 File Mode，每个 Root 一个文件
├── request-<user-message-id>.md     # 仅 File Mode，每个 Request 一个文件
├── reply-<first-message-id>.md      # 仅 File Mode，每个 Reply 一个文件
└── assets/                     # 按实际引用复制，可包含子目录
    └── image.png
```

Text Mode 内嵌 Markdown 文本于 `.canvas` 内；File Mode 为每张卡片写一个 `.md` 文件。

## 4. 输入格式

包根目录的 JSON 可以是单个 Conversation，也可以是 Conversation array。资源位于包内子目录。ZIP 与解压目录采用同一内容结构。

```json
{
  "conversation_id": "chat-a",
  "title": "示例聊天",
  "current_node": "A1",
  "mapping": {
    "client-created-root": {
      "parent": null, 
      "children": ["U1"], 
      "message": null
    },
    "U1": {
      "parent": "client-created-root", 
      "children": ["A1"],
      "message": {
        "id": "U1", "author": {"role": "user"},
        "content": {"content_type": "text", "parts": ["你好"]},
        "metadata": {}, "create_time": 1
      }
    },
    "A1": {
      "parent": "U1", 
      "children": [],
      "message": {
        "id": "A1", "author": {"role": "assistant"},
        "content": {"content_type": "text", "parts": ["你好！"]},
        "channel": "final", "recipient": "all",
        "metadata": {"message_type": "next"}, "create_time": 2
      }
    }
  }
}
```

Conversation ID 取 `conversation_id`，未提供时取顶层 `id`。`mapping` 的每个值称为 `entry`。`entry["message"]` 为 Message 或 `null`。

本工具按以下输入约定处理导出数据。

- 一个 JSON 对应一个 Conversation。即使顶层是 Conversation array，也假定它的元素只有一个。
- Message 非空时，mapping key 总是等于 `message.id`，后文统一称为 `message_id`。
- 每个 Conversation 有一个唯一的原始根，它是 `mapping` 中 `entry["parent"] is None` 的 entry，其 `message` 为 `null`。原始根的 mapping key 可以因来源而异，样本中有 `client-created-root` 和 UUID 两种写法。
- 只有原始根的 Message 为空，原始根的 children 全部指向 User
- 从原始根到任一叶子的路径都经过至少一条 User Message。
- 按 mapping 顺序遍历时，每个非 root entry 的 parent entry 已经出现。
- `entry.children` 列出本 Conversation 中该 entry 的全部直接 child。每个 child 的 `entry.parent` 指回该 entry。
- `parent`、`children` 和 `current_node` 均引用 mapping key。
- 一个输入包内，每个 Conversation ID 只出现一次。
- 本地 Reply 的线性输入约定：在一个 Conversation 里，连续的非 User Message 中间不可能有分叉。
- 跨 Conversation 的公共历史在 Request、Reply 节点层面满足连续前缀约定。沿同一路径，共享节点之前的各层也必须匹配。匹配规则见第 5.3 节。
- 同一 Request 下，同一 Reply 的不同来源副本，两两至少共享一个 Message ID。Reply 的首条 Message 可以不同，内部 Message 也允许缺失。

## 5. 工作流

```text
单个输入包
  → load → raw
  → build_turns → local_roots（每个 Conversation 的本地对话树根）
  → merge → roots（合并后各棵对话树的根）
  → detect → operations
  → render → card_roots（按时间排列的卡片树）、resources
  → layout → positions
  → canvas → canvas、files
  → write → 文件
```

箭头表示执行顺序。各函数的参数见下方伪码，返回值和实例见对应小节。

```python
# pipeline.py
from . import (
    phase_load, phase_build_turns, phase_merge, phase_operations,
    phase_render, phase_layout, phase_canvas, phase_write,
)


def convert(input_path, output_path, *, mode="text", vault_prefix="", write_log=False):
    warning_lines = [] if write_log else None
    raw = phase_load.load(input_path)
    local_roots = phase_build_turns.build_turns(raw, warning_lines=warning_lines)
    roots = phase_merge.merge(local_roots)
    operations = phase_operations.detect(raw, roots)
    card_roots, resources = phase_render.render(raw, roots, operations, warning_lines=warning_lines)
    positions = phase_layout.layout(card_roots)
    canvas, files = phase_canvas.build(
        card_roots, positions, mode=mode, vault_prefix=vault_prefix,
    )
    phase_write.write(
        raw, canvas, files, resources, output_path, warning_lines=warning_lines,
    )
```

以下各 phase 沿用同一个例子：

```text
chat-a：U1 → H1 → T1 → A1
chat-b：U1 → H1 ─────→ A1 → U2 → A2
```

| Message | 内容 |
| --- | --- |
| U1 | User 提问“请画一棵树。” |
| H1 | 隐式 Message。Assistant 的思考内容，两个 Conversation 都有 |
| T1 | 隐式 Message。Tool 的绘图日志，只存在于 chat-a |
| A1 | Assistant 回答“这是树的示意图。”，引用 `assets/tree.png` |
| U2 | User 进行 branch 操作后，追问 “再加一个分支。” |
| A2 | Assistant 回答“已增加一个分支。” |

chat-a 停在 A1。chat-b 从 A1 分支后继续，其 A1 的 `metadata.branching_from_conversation_id` 为 `chat-a`。相同 ID 的 Message 正文一致。

### 5.1 `phase_load.load(input_path) → raw`

**用途** 读取导出包中的 Conversation 并登记包内文件路径，供后续 phase 查询原始 Message 和定位资源。

**输入** 单个 ZIP 或其解压目录。

**输出** `load` 返回一个 dict，名为 `raw`。本例的 `input_path` 指向 `export.zip`。`conversation_a` 和 `conversation_b` 分别是从 `chat-a.json` 和 `chat-b.json` 读取的完整 Conversation 对象。

```python
raw = {
    "input_path": input_path,
    "members": {"chat-a.json", "chat-b.json", "assets/tree.png"},
    "conversations": {
        "chat-a": conversation_a,
        "chat-b": conversation_b,
    },
}
```

| `raw` 的顶层字段 | value 的含义 |
| --- | --- |
| `input_path` | 传给 `load` 的 ZIP 或解压目录的路径 |
| `members` | 包内所有文件的相对路径，类型为 `set[str]` |
| `conversations` | 以 Conversation ID 为 key、完整 Conversation 对象为 value 的 dict |

在每个 Conversation 内，`mapping[message_id]` 给出对应的 `entry`，`entry["message"]` 给出 Message。

**例子** 用 `raw["conversations"]["chat-a"]["mapping"]["A1"]["message"]` 读取 A1。

### 5.2 `phase_build_turns.build_turns(raw) → local_roots`

**用途** 为每个 Conversation 建立一棵本地对话树。每条 User Message 形成一个 Request，这一轮回答的非 User Message 收入 Reply。

**输入** `raw`。对每个 Conversation，按 `entry["parent"] is None` 找到原始根，从该 entry 沿 `children` 向下遍历。

**输出** `local_roots: list[Root]`。每项是一个 Conversation 的本地对话树，由其 Root 对象表示。每份对话 JSON 贡献一项，因此 `len(local_roots) == len(raw["conversations"])`。

```python
# model.py
from dataclasses import dataclass, field
from typing import ClassVar


@dataclass(eq=False, kw_only=True)
class Node:
    kind: ClassVar[str]
    children: list["MessageNode"] = field(default_factory=list)


@dataclass(eq=False)
class Root(Node):
    kind = "root"
    conversation_ids: frozenset[str]


@dataclass(eq=False)
class MessageNode(Node):
    messages: dict[str, list[str]]


class Request(MessageNode):
    kind = "request"


class Reply(MessageNode):
    kind = "reply"
```

| 字段 | 建树时的值 |
| --- | --- |
| `kind` | 由具体类型定义的类属性，取值为 `"root"`、`"request"` 或 `"reply"` |
| `children` | 直接引用子节点。Root 收集各条路径上的首个 Request。遍历一条结构边时，父节点就是正在访问其 `children` 的对象。叶子节点取空列表 |
| `conversation_ids` | Root 的显式来源集合。本地建树时只有所属 Conversation ID，合并或复制时取所有输入 Root 的集合并集 |
| `messages` | 每个本地 Request 或 Reply 有一项 `conversation_id: message_ids`。Request 的列表只含该 User Message ID。Reply 的列表按原始父子顺序列出这份回答的全部成员 ID |

`messages` 保存 Message ID。Message 的正文、附件及 metadata 从对应来源的 `raw` 读取。

对 Request 和 Reply，来源直接取 `node.messages` 的键。合并后的 Request 在各来源中，只可能包含同一个 User Message ID。

Root 的 `conversation_ids` 等于全部直接 Request 子节点来源的并集。以 R05 为例，原聊天包含两个版本的首问，两个分支各继承其中一个版本。合并后的 Root 因此包含三个 Conversation ID。

节点按对象身份比较和散列，可以直接用作字典键。两个节点即使字段相同，也分别对应两个键。

对每个 Conversation 各建一个逻辑 Root。沿原始根的 `children` 访问所有路径。

例如，`messages={"chat-a": ["H1", "T1", "A1"]}` 表示从 chat-a 的 `mapping` 依次取出这三条 Message。

**贯穿示例的返回值**

```python
# chat-a
a_h1 = Reply(messages={"chat-a": ["H1", "T1", "A1"]})
a_u1 = Request(messages={"chat-a": ["U1"]}, children=[a_h1])
a_root = Root(frozenset({"chat-a"}), children=[a_u1])

# chat-b
b_a2 = Reply(messages={"chat-b": ["A2"]})
b_u2 = Request(messages={"chat-b": ["U2"]}, children=[b_a2])
b_h1 = Reply(messages={"chat-b": ["H1", "A1"]}, children=[b_u2])
b_u1 = Request(messages={"chat-b": ["U1"]}, children=[b_h1])
b_root = Root(frozenset({"chat-b"}), children=[b_u1])

local_roots = [a_root, b_root]
```

**Request 的构建** 

每条 `message.author.role == "user"` 的 Message 构成一个 Request。其 `messages` 为 `{conversation_id: [message_id]}`。

原始根的 `children` 全部指向 User Message。为它们分别构建 Request，接到逻辑 Root 下。

对每个 User Message，逐个读取其 `entry["children"]` 中各 ID 对应的 Message。

- 若为 User，构建一个后续 Request，接到当前 Request 下。
- 若为非 User，开启一个独立的 Reply，接到当前 Request 下。这条 Message 是该 Reply 的首个成员，后续成员按下文规则收集。例如，User 的两个 child 都是非 User 时，该 Request 有两个 Reply。

**Reply 的结束位置**

先检查当前成员的全部原始子 Message，再按下表处理。

| 当前成员的原始子 Message | 动作 |
| --- | --- |
| 至少有一个 User | 在当前成员处结束 Reply。每个 User 分别建成它的后续 Request |
| 没有子 Message | 在当前成员处结束 Reply |
| 只有一个子 Message，且为非 User | 把它追加到当前 Reply 的成员序列，继续向下 |
| 有多个子 Message，且全为非 User | 超出本地 Reply 的线性输入约定。报告 Conversation ID 和当前 Message ID，停止转换 |

注意：上述表格的第一行中，如果 User 还有非 User 兄弟，这些非 User 续写仅保存在 `raw` 中。对这个父 Message 向 `stderr` 打印一条 `WARNING`，列出 Conversation ID、当前成员 ID 及所有被跳过的非 User 子 Message ID。转换继续。沿跳过的续写若又遇到 User，则从该 User 恢复建树，把它接到刚结束的 Reply 下。其原始接续位置仍取该来源的 `entry.parent`。

### 5.3 `phase_merge.merge(local_roots) → roots`

**用途** 合并具有公共历史的本地对话树。

**输入** `local_roots: list[Root]` 表示本地对话树的列表，每棵树通过它的 Root 访问。遍历各根下的 Request、Reply 及其父子边。输入对象只读。

**输出** `roots: list[Root]` 表示合并后的对话森林。每组直接或间接共享起始 User Message ID 的 Conversation 形成一棵对话树，各有一个 Root。结果中任意两棵树都不能继续合并。每个逻辑节点各建一个新的对应类型的对象。贯穿示例的完整结果如下。

```python
a2 = Reply(messages={"chat-b": ["A2"]})
u2 = Request(messages={"chat-b": ["U2"]}, children=[a2])
h1 = Reply(messages={"chat-a": ["H1", "T1", "A1"], "chat-b": ["H1", "A1"]}, children=[u2])
u1 = Request(messages={"chat-a": ["U1"], "chat-b": ["U1"]}, children=[h1])
root = Root(frozenset({"chat-a", "chat-b"}), children=[u1])

roots = [root]
```

**合并规则**

按第 4 节的连续前缀约定，两棵树可合并，当且仅当它们共享至少一个起始 Request。令 `S(T)` 表示树 T 的各个起始 Request 所含的 User Message ID 集合。这些 ID 从各节点的 `messages` 读取。则有：

```text
A 与 B 可合并 ⇔ S(A) ∩ S(B) ≠ ∅
合并成功时，S(merge_tree(A, B)) = S(A) ∪ S(B)
```

这等价于：两棵树存在一对根到节点的路径，去掉逻辑 Root 后具有非空公共前缀。此前缀至少包含一个 Request。逻辑 Root 本身不代表公共历史。每棵输入树保持完整，一个 Root 下的多个起始 Request 不拆成多棵树。

外部接口 `merge(local_roots)` 处理对话森林。内部函数 `merge_tree(tree1, tree2)` 接收两个 Root，按以下步骤合并两棵树。成功时返回新的 Root，不能合并时返回 `None`。

1. **比较起始 Request。** 比较两个 Root 的直接子节点。若没有包含相同 User Message ID 的 Request，返回 `None`。若存在匹配项，合并两个 Root，并继续处理它们的 `children`。
2. **在 children 中匹配。** 只比较已匹配父节点下的同类子节点。Request 按 `messages` 中的 User Message ID 匹配。Reply 比较各自全部 `messages.values()` 中的成员 ID 集合，共享任一 Message 即可。不要求一份 Reply 的成员序列是另一份 Reply 的成员序列前缀。
3. **递归合并匹配项。** 匹配的节点合为一个节点，再按相同规则合并它们的 `children`。
4. **保留未匹配项。** 两边未匹配的子节点及其全部后代，都保留到合并后节点的 `children` 中。若两边完全没有匹配项，直接拼接两个子森林。不越过未匹配节点，到更深的层级继续寻找匹配。

合并 Root 时，`conversation_ids` 取所有输入 Root 的来源并集。复制单棵树也保留其来源。合并 Request 和 Reply 时，`messages` 按 Conversation ID 合并，保留每个来源的完整成员序列及其原始顺序。不同来源的列表分别保存。

输出节点均为新对象，未匹配的子树也复制，输入对象保持只读。每个 Request 和 Reply 恰有一个结构父节点。

**交换律与结合律**

`merge_tree` 满足交换律：`merge_tree(A, B)` 与 `merge_tree(B, A)` 的结果相同。这里比较父子关系、节点类型、来源及各来源的成员序列。比较时忽略 `children` 的排列顺序、`messages` 的字典迭代顺序及 Python 对象身份；成员列表内的顺序必须一致。不能合并时，两个方向都返回 `None`。

`merge_tree` 不满足无条件结合律。它是部分合并操作，`None` 不能作为下一次合并的树。例如，`S(A) = {U1}`、`S(B) = {U2}`、`S(C) = {U1, U2}`。先合并 A、B 得到 `None`，无法继续与 C 合并。先合并 B、C，再合并 A，则能得到一棵完整的树。若两种括号方式中的每一步均可合并，则结果相同。

外部接口 `merge(local_roots)` 结束时必须保证不存在还能合并的两棵树。

**外层合并算法**

`merge(local_roots)` 保留暂时不能合并的树。每加入一棵输入树，都与已有结果逐棵比较。合并成功后继续扫描，不能在首次成功后退出。以下伪码展示外层控制流程。

```python
from copy import deepcopy


def merge(local_roots):
    roots = []
    for current in deepcopy(local_roots):
        remaining = []
        for existing in roots:
            combined = merge_tree(current, existing)
            if combined is None:
                remaining.append(existing)
            else:
                current = combined
        roots = remaining + [current]
    return sorted(roots, key=lambda root: min(root.conversation_ids))
```

每轮开始时，`roots` 中各树的起始 User Message ID 集合两两不相交。若当前树与 A 不匹配，随后与 B 合并，B 的起始 User Message ID 也不会与 A 重叠。因此，合并后仍不匹配 A，无须重新扫描 A。这个性质来自前述集合相交判据和合并取并集的规则。

算法结束后，必须保证不存在还能合并的两棵树，即任意两个输出 Root 的起始 User Message ID 集合不相交。改变 `local_roots` 的顺序，不影响上述意义下的合并结果。

**Reply 的首条 Message ID 不同的构造例。** 同一 Request 在 chat-a 中的回复为 `[H, A]`，在 chat-b 中只剩 `[A]`，之后接 U2。共有成员 A 使它们归入同组。合并后的 `messages` 为 `{"chat-a": ["H", "A"], "chat-b": ["A"]}`，U2 成为这个 Reply 的子节点。

**图片 Branch 示例。** I 是生成图片的 Tool Message，D 是隐式图片记录，L 是工具日志，S 是思考摘要。

```text
原聊天   U → Reply[I, D, L, S] → V
分支     U → Reply[I]          → W

合并后   U → Reply
                ├─ V    原聊天中 V 的原始 parent 是 S
                └─ W    分支中 W 的原始 parent 是 I
```

### 5.4 `phase_operations.detect(raw, roots) → operations`

**用途** 识别 Branch、Edit 和 Retry。`phase_canvas` 在对应的父子连线上标注操作。

**输入** `raw` 和合并后的 `roots: list[Root]`。沿 `node.children` 遍历合并后的树，逐条检查 `parent → child` 边，包括 Root 到各起始 Request 的边。对 Request 和 Reply，均用 `node.messages` 定位对应来源的 Message。`raw` 提供节点未保存的操作标记、`create_time` 和原始 `entry.parent`。

**输出** `operations` 是以 child Node 对象为键的字典。`type` 是操作标签，`basis` 是判据。Branch 还保存原始锚点及其指向的来源 Conversation。以下示例沿用第 5.3 节的节点对象。只有 `h1 → u2` 这条结构边获得标注，锚点是回复内的 A1。

```python
operations = {
    u2: {
        "type": "branch", "basis": "branching_from_conversation_id",
        "anchor_message_id": "A1", "origin_conversation_id": "chat-a",
    },
}
```

确认一条边的操作后，写入 `operations[child]`。每个 Request 和 Reply 恰有一个结构父节点，因此 child 对象可以唯一定位其入边。只有 Root 没有入边。不能确认操作的边保持普通连线。

| 操作 | 检查位置 | 标注规则 |
| --- | --- | --- |
| Retry | 同一 Request 下的多个 Reply | 只比较同一 Conversation 中的多个 Reply。Reply 开头的 Assistant 带有 `metadata.message_type == "variant"` 时，将该 Reply 的入边标为 `retry` |
| Edit | 同一 Root 或同一 Reply 下的多个 Request | 只比较在同一 Conversation 中出现的兄弟 Request。若其中一条 User Message 的 `create_time` 严格晚于另一条，其入边标为 `edit`。时间缺失或相同的两条消息本身无法确定先后 |
| Branch | 含特殊字段的 `Node` | 用 `metadata.branching_from_conversation_id` 确定 Branch 锚点位置。找到锚点后的第一个新增节点，将其入边标为 `branch` |

### 5.5 `phase_render.render(raw, roots, operations) → (card_roots, resources)`

**用途** 先为合并后的每个 Root、Request 和 Reply 生成一张 Card 并连接父子卡片，再单独遍历卡片树，排定它们的显示顺序。

**输入** 从 `roots` 开始，沿合并后的对话树访问节点。Root 的 `conversation_ids` 提供整棵树的来源。Request 和 Reply 的 `messages` 提供各来源的成员序列。`raw` 提供 Conversation 创建时间和原始 Message。`operations` 提供子卡片的入边标签。

**输出** 返回卡片树的根列表和资源集合 `(card_roots, resources)`。

```python
# model.py
from dataclasses import dataclass, field


@dataclass(eq=False)
class Card:
    kind: str
    representative_id: str
    representative_timestamp: float | None
    text: str
    incoming_label: str | None = None
    children: list["Card"] = field(default_factory=list)
```

| 返回值 | 含义 |
| --- | --- |
| `card_roots: list[Card]` | 每张 Card 保存 `kind`、代表 ID（`representative_id`）、原始创建时间（`representative_timestamp`）、完整 Markdown（`text`）、入边标签（`incoming_label`）和子卡片列表（`children`） |
| `resources: set[str]` | 正文和 callout 实际引用的包内文件相对路径 |

与 `Node` 一样，`Card` 按对象身份比较和散列。布局阶段用卡片对象作为 `positions` 的键，Canvas 输出阶段用同一对象取回它的坐标和尺寸。

贯穿示例中，五个 `body_*` 分别代表五张卡片的 Markdown。只有 U2 的入边带有 `branch` 标签。

```python
a2_card = Card("reply", "A2", 1795025782, body_a2)
u2_card = Card("request", "U2", 1795025780, body_u2, incoming_label="branch", children=[a2_card])
h1_card = Card("reply", "H1", 1795025574, body_h1, children=[u2_card])
u1_card = Card("request", "U1", 1795025572.894, body_u1, children=[h1_card])
root_card = Card("root", "chat-a", 1795025572, body_root, children=[u1_card])
card_roots = [root_card]
resources = {"assets/tree.png"}
```

**处理顺序**

以 `h1` 为例，它保存了两个来源的回复：

```python
# h1.messages
{
    "chat-a": ["H1", "T1", "A1"],
    "chat-b": ["H1", "A1"],
}
```

我们希望 H1、T1、A1 各展示一次，同时知道每条 Message 来自哪些 Conversation。因此，先整理消息顺序和来源，再从 `raw` 读取正文。

```text
归并节点内的成员序列 → 读取原始 Message → 判定显隐并生成内容 → 组装节点 Markdown
```

资源在生成 Message 内容时定位并登记。

**1. 归并节点内的成员序列**

这一步把各来源的成员序列整理成一份有序列表，并保留每条 Message 的全部来源。分为四个步骤：

1. 来源排序。
2. 汇集每条 Message 的来源。
3. 建图。
4. 拓扑排序。

**1.1 来源排序**

同一 Message 可能出现在多个 Conversation 中。读取正文时，我们优先使用较早建立的 Conversation 中的副本。

对 Root 的 `conversation_ids` 或消息节点的 `messages` 键排序，得到来源列表 `source_order`。

- 按 Conversation 顶层的 `create_time` 升序排列。
- 创建时间相同时，按 Conversation ID 字典序排列。
- `create_time` 缺失或为 `null` 的来源排在后面，再按 Conversation ID 排列。

`render` 按这个顺序将所有来源写入卡片的 YAML。对于 Root，它同时取 `source_order[0]` 作为入口卡的 `representative_id`。

本例假设 chat-a 早于 chat-b 建立，因此：

```python
source_order = ["chat-a", "chat-b"]
```

后续的消息来源列表和节点的 YAML 来源列表都采用此顺序。

**1.2 汇集每条 Message 的来源**

这一步是把“每个 Conversation 包含哪些 Message”，转换成“每个 Message 出现在哪些 Conversation”。

1. 读取 chat-a，登记 H1、T1、A1。它们的来源都是 `["chat-a"]`。
2. 读取 chat-b，H1、A1 已经登记，给它们的来源列表追加 `"chat-b"`。

按 `source_order` 遍历，并按各来源的原始成员顺序登记，将每个 Message ID 及其来源列表保存到 `message_sources` 字典：

```python
message_sources = {
    "H1": ["chat-a", "chat-b"],
    "T1": ["chat-a"],
    "A1": ["chat-a", "chat-b"],
}
```

字典中，每个值都是一条 Message 的来源 Conversation ID 列表。后文将这个列表称为 `conversation_ids`，类型为 `list[str]`。例如，H1 的 `conversation_ids` 是 `["chat-a", "chat-b"]`，T1 的则是 `["chat-a"]`。

**1.3 建图**

按上述 `source_order` 遍历每份成员序列，为当前节点建立一张临时有向图：

- 顶点 ID 为 `message_id`。同一 ID 只建立一个顶点。
- 顶点保存 `conversation_ids: list[str]`，记录该 Message 的全部来源。
- 每份序列中相邻的 Message 形成一条有向边，表示先后关系。重复的边只保留一次。

本例的两份序列是：

```text
chat-a：H1 → T1 → A1
chat-b：H1 ─────→ A1
```

chat-a 提供 `H1 → T1`、`T1 → A1` 两条边，chat-b 提供 `H1 → A1`。

输入约定：同一节点内，各来源的先后关系合并后形成有向无环图。

**1.4 拓扑排序**

保留全部边，进行拓扑排序，再把每个 Message ID 和它的来源列表配成 `(message_id, conversation_ids)`，得到 `merged_messages` 列表。

列表顺序就是最终的消息展示顺序：

```python
merged_messages: list[tuple[str, list[str]]] = [
    ("H1", ["chat-a", "chat-b"]),
    ("T1", ["chat-a"]),
    ("A1", ["chat-a", "chat-b"]),
]
```

拓扑排序有时会遇到多个可输出的顶点。例如，另一个节点的来源序列是：

```text
chat-a：H1 → T1 → A1
chat-b：H1 → T2 → A1
```

输出 H1 后，T1、T2 都可以输出，因为它们的前置消息都已输出。数据要求两者都在 A1 前面，但没有规定 T1、T2 谁先。

此时按构图时首次登记的顺序选择。本例先读取 chat-a，所以先登记 T1，结果为 `H1 → T1 → T2 → A1`。

对每个 Request 或 Reply 都单独执行上述归并。`node.messages` 保存各来源的原始序列。`render` 遍历归并结果生成正文时，将第一个 Message ID 记为卡片的 `representative_id`。Request 只有一个 User Message ID。

例如，同一个 Reply 的两份来源分别记录了 `A → T → B` 和 `H → A`。合并后的拓扑顺序是 `H → A → T → B`，所以代表 ID 是 `H`。即使 H 是折叠显示的消息，File Mode 也使用 `reply-H.md`。

`representative_timestamp` 取代表记录的 `create_time`，单位是 Unix 秒，保留原始小数部分。Root 使用代表 Conversation 的顶层时间。Request 和 Reply 使用代表 Message 的时间，优先读取该消息的第一份来源副本。如果该副本缺少时间，就按来源顺序查找同一 Message ID 的其他副本。都缺失时取 `None`。

**2. 读取原始 Message**

现在已经知道要展示哪些 Message，以及它们的顺序和来源。正文仍保存在 `raw` 中。

遍历 `merged_messages`，对每个 `(message_id, conversation_ids)`，选择第一个来源读取正文：

```python
conversation_id = conversation_ids[0]
message = raw["conversations"][conversation_id]["mapping"][message_id]["message"]
```


**3. 判定显隐并生成内容**

按归并后的顺序处理每条 Message：先判定显隐，再生成普通正文或折叠 callout。生成内容时，同时定位并登记引用的资源。

**3.1 判定显隐**

显式 Message 是应在正文中直接展示的内容，以 ChatGPT 网页正文的阅读内容为参照。只定义 `is_explicit(message)`，其余 Message 均为隐式：

```python
if is_explicit(message):
    # 生成普通正文
    ...
else:
    # 生成折叠 callout
    ...
```

| Message | 直接显示的内容 |
| --- | --- |
| User | 实际提问和上传附件 |
| Assistant | 面向用户的公开回复片段，包括公开 commentary |
| Tool | 实际交付给用户的图片、音频或附件 |

程序先检查 Message 是否面向对话、允许直接展示，再按角色判断：

- 面向对话：`recipient` 为 `"all"`、`null` 或字段缺失。
- 允许直接展示：`metadata.is_visually_hidden_from_conversation` 不为真，内容类型不是 `user_editable_context` 或 `model_editable_context`。
- Assistant 的公开回复：`channel` 不为 `"analysis"`，内容类型不是 `thoughts` 或 `reasoning_recap`，且 `metadata.is_thinking_preamble_message` 不为真。`text` 回复还须有可展示内容。
- Tool 的交付内容：存在媒体指针、执行结果图片或附件声明，且 `author.name` 不为 `"file_search"`、`metadata.command` 不为 `"context_stuff"`。

Assistant 的 `text` 有非空白文本、结构化 part、非空白 `metadata.model_dil_v2.fallbackMarkdown`、媒体或附件之一，即有可展示内容。

例如，`file_search` 记录即使含有图片指针，也不满足上述显式条件，应放入 callout。交付给用户的图片即使在包内缺失，仍属于显式内容，只是链接改为缺失提示。

**3.2 生成消息内容**

按 `merged_messages` 的顺序逐条生成内容。本例中，H1 是思考，T1 是工具日志，A1 是公开答复，因此输出顺序为：

```text
H1 的折叠 callout
T1 的折叠 callout
A1 的公开正文
```

- 显式 Message 生成普通正文。每条隐式 Message 独占一个默认折叠的 `> [!note]-` callout。
- callout 标题注明角色和 Message ID，可附工具名、调用目标或内容类型。标题各项用两侧带空格的半角连字符分隔。不同 Message ID 即使正文相同，也分别展示。
- callout 块内每一行都加 `>`，包括空行和代码围栏。相邻 callout 之间留一行不带 `>` 的空行，使每条记录能单独展开。[Obsidian callout 语法](https://obsidian.md/help/callouts)
- 保留 Markdown 标题、代码块、列表、表格和数学表达式。对 `text` 优先使用非空白的 `metadata.model_dil_v2.fallbackMarkdown`，否则读取原始 `content`。`multimodal_text` 按原始 parts 顺序显示文字和媒体。未知内容用 JSON 代码块展示，空内容显示 `(No content)`。

**3.3 定位并登记资源**

渲染图片、音频或附件时，需要找到包内实际文件，生成链接，并把文件路径加入 `resources`。正文和 callout 使用相同规则。

从 Markdown 链接、图片或音频 part 的 `asset_pointer`、`metadata.aggregate_result.messages[].image_url` 和 `metadata.attachments` 查找文件。优先使用明确的包内路径。只有文件名或文件 ID 时，须能唯一匹配且类型相符。

有时，附件保留上传时的名称，图片 part 却指向导出后的文件名。假设同一条 Message 中有以下两份描述：

| 信息 | 附件记录 | 图片 part |
| --- | --- | --- |
| 名称或路径 | `photo.png` | `assets/image-a1b2.png` |
| 类型 | PNG 图片 | PNG 图片 |
| 字节数 | 123456 | 123456 |
| 宽高 | 800 × 600 | 800 × 600 |

如果不能通过附件名直接找到文件，可以根据类型、字节数和宽高，推断两份描述对应同一张图片。但这次配对必须唯一：这个附件只匹配一个图片 part，该 part 也只匹配这个附件。

匹配成功后，使用图片 part 提供的实际路径：

```markdown
![photo.png](assets/image-a1b2.png)
```

每次采用这种属性推断匹配，都向 `stderr` 打印一条 `WARNING`。警告列出所选来源的 Conversation ID、Message ID、附件原名和采用的包内路径，并说明匹配依据是图片类型、字节数和宽高。转换继续。

资源链接和提示按以下规则生成：

- 包内已有的图片使用相对路径嵌入，其他附件按相对路径链接。保留包内文件名和相对目录，并编码空格等 URL 字符。
- 文件引用标记能通过 `metadata.content_references` 对应到文件名时，在正文中显示该名称。普通网页链接、代码块和行内代码保留原文。
- 资源缺失时在文件名后注明原因，例如 `photo.png (original file not included in the export)`。匹配有歧义时显示 `photo.png (no unique match for the original file)`。提取文本属于提供它的 Message。

资源读取范围限于 `raw["members"]`。只有实际引用的包内文件进入 `resources`，同一路径只登记一次。文件复制由 `phase_write` 完成。

Text Mode 和 File Mode 共用 Markdown 和资源集合。正文中的资源路径均相对于输出目录。

**4. 组装节点 Markdown**

将前面生成的消息内容组装成节点的完整 Markdown，依次包含：

1. 节点的 YAML 来源信息，放在文档开头，用 `---` 包围。
2. 正文首行用普通文本显示系统本地时间，采用 `M/D/YYYY, h:mm:ss AM/PM` 格式。时间缺失时显示 `Time unavailable`。
3. Root 的 `## Conversation root`、Request 的 `## You` 或 Reply 的 `## ChatGPT` 标题。
4. 对于 Request 和 Reply，按归并顺序生成正文和 callout。

YAML 的 `sources` 按上述顺序列出该节点的各 Conversation ID 及其原始标题。

结果写入 `card.text`。即使 Reply 的成员全部为隐式 Message，也生成对应的 Markdown。

**贯穿示例** 前面已将 `h1` 的两份来源序列归并为 `H1 → T1 → A1`。假设系统时区为 UTC+8，下面展示各卡片的 Markdown。

`root_card.text` 记录了原聊天和分支两个来源。

```markdown
---
sources:
  - conversation_id: "chat-a"
    title: "画树"
  - conversation_id: "chat-b"
    title: "画树的另一个版本"
---

11/19/2026, 2:12:52 AM

## Conversation root
```

以下是 `u1_card.text` 的完整内容。

```markdown
---
sources:
  - conversation_id: "chat-a"
    title: "画树"
  - conversation_id: "chat-b"
    title: "画树的另一个版本"
---

11/19/2026, 2:12:52 AM

## You

请画一棵树。
```

`h1_card.text` 的完整内容如下。H1、T1 各有一个可单独展开的 callout，原始成员 A1 的公开答复和图片在这张 Reply 卡片内直接显示。

```markdown
---
sources:
  - conversation_id: "chat-a"
    title: "画树"
  - conversation_id: "chat-b"
    title: "画树的另一个版本"
---

11/19/2026, 2:12:54 AM

## ChatGPT

> [!note]- assistant - thoughts - H1
> 先确定树的主干与分支。

> [!note]- tool - text - T1
> 绘图请求已接收。

这是树的示意图。

![树的示意图](assets/tree.png)
```

`u2_card.text` 在 `## You` 下写 U2 的提问。A2 的答复单独写在 `a2_card.text` 的 `## ChatGPT` 下。这两张卡片的来源都是 chat-b。五张卡片共返回 `resources = {"assets/tree.png"}`。

**5. 排列卡片树**

建好全部卡片后，`render` 调用 `_sort_card_forest(card_roots)`。这个函数分别对入口卡列表和每张卡自己的 `children` 列表按 `representative_timestamp` 升序排列。相同时间用 `representative_id` 的字典序决定先后。缺失时间排在末尾，再按 ID 排列。整个过程只重排新建的卡片列表，后续阶段按列表已有顺序遍历。

### 5.6 `phase_layout.layout(card_roots) → positions`

**用途** 估算每张卡片的尺寸，再按对话树安排位置。

**输入** `card_roots` 提供已经排好顺序的卡片树，`card.text` 提供估算卡片高度所需的 Markdown。

**输出** `positions` 以 Card 对象为键。每项保存卡片左上角的坐标 `x`、`y` 和尺寸 `width`、`height`，均为整数像素。

**1. 估算卡片尺寸**

- 宽度固定为 640，高度限制在 260～1200。
- 只计算默认可见的正文和折叠 callout 的标题。YAML 和折叠块内的内容不计入高度。
- 文字、代码和表格按每行约 72 个半角单位、行高 22 估算。中文按两个单位计，链接只计显示文字。
- 上下留白合计 100，每张默认显示的图片预留 340 的高度。

这些数值用于估算初始尺寸。卡片的高度上限不影响 Markdown 正文的完整性。

**2. 按对话树摆放**

- 从左到右依次摆放 `card_roots` 中的整棵树。每张 Root 顶部位于 `y = 0`，在各起始 Request 上方居中。各起始 Request 的整棵子树横向并排，间距为 220。
- 同一父卡下按 `card.children` 的顺序从左到右摆放每棵子树。
- 子卡片顶部位于父卡片底部下方 140 处。父卡片居中放在它的直接子卡片上方。
- 所有卡片的矩形区域必须互不重叠。纵向范围重叠的任意两张卡片，横向间距至少为 80。

**贯穿示例** 为说明坐标计算，假设带图片的 `h1` 高度为 640，其余四张卡片均为 260。

```python
positions = {
    root_card: {"x": 0, "y": 0,    "width": 640, "height": 260},
    u1_card:   {"x": 0, "y": 400,  "width": 640, "height": 260},
    h1_card:   {"x": 0, "y": 800,  "width": 640, "height": 640},
    u2_card:   {"x": 0, "y": 1580, "width": 640, "height": 260},
    a2_card:   {"x": 0, "y": 1980, "width": 640, "height": 260},
}
```

`h1` 的底部为 `800 + 640 = 1440`，所以 `u2` 的顶部为 `1440 + 140 = 1580`。Text Mode 和 File Mode 共用这组坐标。

### 5.7 `phase_canvas.build(...) → (canvas, files)`

**用途** 生成 Canvas 卡片和连线，并确定要写出的 Markdown 文件。

**输入** `card_roots`、`positions`，以及 `mode` 和 `vault_prefix`。

**输出** 返回 `(canvas, files)`：

| 返回值 | 内容 |
| --- | --- |
| `canvas` | 包含 `nodes` 和 `edges` 两个列表的字典，字段遵循 [JSON Canvas 规范](https://jsoncanvas.org/spec/1.0/) |
| `files: dict[str, str]` | Markdown 文件名到正文的映射；Text Mode 为空字典 |

**1. 生成卡片**

按 `card_roots` 顺序逐棵做深度优先先序遍历，子卡顺序同第 5.6 节。每棵树从 Root 入口卡开始。为所有卡片连续编号 `card-1`、`card-2` 等，用字典 `canvas_ids: dict[Card, str]` 保存卡片到 ID 的对应关系。

卡片的坐标和尺寸取自 `positions[card]`。两种模式的内容如下。

| 模式 | 卡片字段 | Markdown 文件 |
| --- | --- | --- |
| Text Mode | `type: "text"`，`text: card.text` | 不生成 |
| File Mode | `type: "file"`，`file: <vault_prefix>/<filename>` | `files[filename] = card.text` |

File Mode 读取 `card.representative_id`，按 `<kind>-<representative_id>.md` 生成文件名。

- Root 使用 `root-<代表 Conversation ID>.md`，ID 对应入口卡 YAML 的第一项来源。同一批聊天以不同顺序读入时得到相同文件名。如果之后补入更早的来源，代表 ID 可能改变。
- Request 使用 `request-<User Message ID>.md`。
- Reply 使用 `reply-<首个 Message ID>.md`，ID 取自合并后的拓扑顺序。

卡片的 `file` 相对于 Vault 根目录。`vault_prefix` 为空时，直接取 `filename`。

**2. 生成连线**

每条 `parent → child` 关系生成一条连线，ID 为 `edge:<父卡片ID>:<子卡片ID>`。卡片 ID 从 `canvas_ids` 读取。每棵树只有 Root 没有入边。

- 从父卡片底部连到子卡片顶部，箭头指向子卡片。
- 若 `child.incoming_label` 有值，将它写入 `label`。普通连线省略此字段。

**贯穿示例** 使用 File Mode，`vault_prefix = "Imports/ChatGPT"`，坐标沿用第 5.6 节：

```python
canvas = {
    "nodes": [
        {"id": "card-1", "type": "file", "file": "Imports/ChatGPT/root-chat-a.md", **positions[root_card]},
        {"id": "card-2", "type": "file", "file": "Imports/ChatGPT/request-U1.md", **positions[u1_card]},
        {"id": "card-3", "type": "file", "file": "Imports/ChatGPT/reply-H1.md", **positions[h1_card]},
        {"id": "card-4", "type": "file", "file": "Imports/ChatGPT/request-U2.md", **positions[u2_card]},
        {"id": "card-5", "type": "file", "file": "Imports/ChatGPT/reply-A2.md", **positions[a2_card]},
    ],
    "edges": [
        {"id": "edge:card-1:card-2", "fromNode": "card-1", "fromSide": "bottom",
         "toNode": "card-2", "toSide": "top", "toEnd": "arrow"},
        {"id": "edge:card-2:card-3", "fromNode": "card-2", "fromSide": "bottom",
         "toNode": "card-3", "toSide": "top", "toEnd": "arrow"},
        {"id": "edge:card-3:card-4", "fromNode": "card-3", "fromSide": "bottom",
         "toNode": "card-4", "toSide": "top", "toEnd": "arrow", "label": "branch"},
        {"id": "edge:card-4:card-5", "fromNode": "card-4", "fromSide": "bottom",
         "toNode": "card-5", "toSide": "top", "toEnd": "arrow"},
    ],
}
files = {
    "root-chat-a.md": root_card.text,
    "request-U1.md": u1_card.text,
    "reply-H1.md": h1_card.text,
    "request-U2.md": u2_card.text,
    "reply-A2.md": a2_card.text,
}
```

连线结果为 `card-1 → card-2 → card-3 ──branch──→ card-4 → card-5`。Branch 锚点 A1 位于 `h1` 内，因此标签标在 `h1 → u2` 的连线上。

### 5.8 `phase_write.write(...) → None`

**用途** 写出 Canvas、可选的警告日志和 Markdown，并复制引用的资源。

**输入** `raw`、`canvas`、`files`、`resources`、`output_path` 和 `warning_lines`。警告始终实时显示在 `stderr`。`warning_lines` 默认为 `None`，表示文件日志关闭。指定 `--write-log` 时，此列表保存本次转换的警告原文。

**输出** 返回 `None`，文件写入 `output_path`。

**写入步骤**

按第 3.2 节约定，创建或使用空输出目录。转换成功时一并交付以下文件。

1. 将 `canvas` 序列化为 JSON，写入 `chatgpt-to-ob-canvas.canvas`。
2. 遍历 `files`，在输出目录下按文件名写入对应 Markdown。
3. 从 `raw["input_path"]` 对应的 ZIP 或目录读取 `resources` 中的资源，原样复制到输出目录。保持包内相对路径并创建所需子目录，目标须位于输出目录内。
4. 指定 `--write-log` 时，在 Canvas 旁写出 `chatgpt-to-ob-canvas.log`，按发生顺序逐行保留警告原文。零警告时只写一行 `Warnings: 0`。写入失败时日志与其他本次产物一同回滚。

Canvas、日志和 Markdown 使用 UTF-8。

**贯穿示例** 使用 File Mode 并指定 `--write-log` 时，`output` 中的文件如下。

```text
output/
├── chatgpt-to-ob-canvas.canvas
├── chatgpt-to-ob-canvas.log
├── root-chat-a.md
├── request-U1.md
├── reply-H1.md
├── request-U2.md
├── reply-A2.md
└── assets/
    └── tree.png
```

本例的 `vault_prefix` 为 `Imports/ChatGPT`。将 `output` 内的全部内容放到 Vault 的 `Imports/ChatGPT/` 下，再打开 `.canvas` 文件。
