# chatgpt-to-ob-canvas

把 ChatGPT Exporter 导出的聊天转换成 Obsidian Canvas。

每棵对话树从一张 `Conversation root` 入口卡片开始，每个提问和回答各占一张卡片，分支聊天的公共历史只显示一次。连线上的 `edit`、`retry` 和 `branch` 分别表示编辑提问、重新生成回答和创建分支。编辑首条提问时，原版和新版都接在同一张入口卡下，通往新版的连线标为 `edit`。

入口卡和同一父卡下的子卡分别按创建时间从左到右排列，每张卡片连同它的整棵子树一起排。入口卡取其最早来源聊天的创建时间，提问卡取用户消息的创建时间，回答卡取合并后第一条消息的创建时间。时间相同时按代表 ID 排列，缺少时间的卡片排在最后。

两种输出模式都会在 YAML 来源信息下方、卡片标题上方显示系统本地时间，例如 `11/19/2026, 2:12:52 AM`。排序保留原始时间的小数秒，正文显示到秒。时间缺失时显示 `Time unavailable`。

## 安装与运行

需要 Python 3.11 或更新版本。在仓库目录激活虚拟环境后，用下面的命令安装并转换一个导出包。

```console
python -m pip install -e .
chatgpt-to-ob-canvas export.zip -o output
```

在 ChatGPT Exporter 中选择 OpenAI Official Format / JSON，并将图片保存为独立文件。命令接受一个 ZIP，也可以传入它的解压目录。输出目录须为空或尚未创建。默认把 Markdown 嵌在 `chatgpt-to-ob-canvas.canvas` 中。把整个输出目录放入 Vault 后，即可打开 Canvas 阅读对话。

如果希望在 Obsidian 中单独编辑每张卡片的 Markdown，可以直接将文件写入 Vault 的子目录。

```console
chatgpt-to-ob-canvas extracted-directory -o MyVault/Imports/ChatGPT --mode file --vault-prefix Imports/ChatGPT
```

`--vault-prefix` 填写输出目录相对于 Vault 根目录的路径。两种模式都会复制正文或折叠块引用的包内资源。若导出包缺少原件，卡片会显示文件名和缺失提示。转换在本地完成。

File Mode 的入口、提问和回答文件分别使用 `root-`、`request-` 和 `reply-` 前缀。入口卡的 `sources` 按聊天创建时间列出整棵树的来源，入口文件取首项的 Conversation ID 命名。

提问文件使用该条用户消息的 ID。回答文件使用各来源合并后排在第一条的消息 ID，即使这条消息在卡片中折叠显示。

## 运行测试

安装项目后，在仓库根目录运行 `python -m unittest discover -v`。测试使用 `samples/` 下的导出包和临时目录。
