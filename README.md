[简体中文](./README.md) | [English](./README.en.md)

Use https://github.com/chansey97/obsidian-chatgpt-to-canvas instead.

# chatgpt-to-ob-canvas

把 ChatGPT Exporter 导出的聊天记录在本地转换成 Obsidian Canvas。你可以从入口卡开始，沿着连线阅读对话，查看一个提问如何演变出多个回答和分支。

## 功能

- **合并公共历史**：多个聊天从同一段对话分支时，共享的提问和回答只显示一次。
- **每个提问和回答各占一张卡片**：从任意一张卡片都能沿连线找到后续对话。
- **按时间排列**：入口卡从左到右按创建时间排列，同一父卡下的各条分支也按此顺序展开。
- **标记对话操作**：连线上的 `edit` 表示编辑提问，`retry` 表示重新生成回答，`branch` 表示从这里创建了分支聊天。
- **显示卡片时间**：每张卡片的标题上方都显示系统本地时间。
- **查看隐藏的工具调用**：工具调用默认折叠，展开即可阅读调用内容。
- **查看隐藏 gpt-image 提示词**：如果导出包保留了绘图提示词，可以在图片回复卡片中展开绘图工具调用查看。

## 用法

### 前置条件

1. 在浏览器中安装 [Tampermonkey 扩展](https://www.tampermonkey.net/)。
2. 通过 Tampermonkey 安装并启用 [ChatGPT Exporter 用户脚本](https://github.com/pionxzh/chatgpt-exporter)。
3. 安装 [Obsidian](https://obsidian.md/download)，用于打开生成的 Canvas。

### 安装

**Windows x64 便携版（Portable）**

从 [Releases](https://github.com/chansey97/chatgpt-to-ob-canvas/releases) 下载 `chatgpt-to-ob-canvas-x64.zip` 并完整解压。便携版自带 Python。在 exe 所在目录打开 PowerShell，运行 `.\chatgpt-to-ob-canvas.exe --help` 即可查看帮助。

**从源码安装**

下载或克隆本仓库，在源码目录中使用 Python 3.11 或更高版本运行：

```console
python -m pip install .
```

### CLI 参数

| 参数 | 用途 |
| --- | --- |
| `INPUT` | 必填。ChatGPT Exporter 导出的 JSON ZIP 文件或其解压目录。 |
| `-o DIR`、`--output DIR` | 输出到新目录或空目录，默认为 `output`。 |
| `--mode {text,file}` | `text` 将正文嵌入 Canvas（默认），`file` 为每张卡片生成独立 Markdown 文件。 |
| `--vault-prefix PATH` | File Mode 下，输出目录相对于 Obsidian 仓库（Vault）根目录的路径。直接输出到 Vault 根目录时可省略。 |
| `--write-log` | 在 Canvas 旁保存警告日志。默认关闭，两种模式均可使用。 |
| `-h`、`--help` | 查看命令帮助。 |
| `--version` | 查看版本号。 |

### 典型用法

1. 在 ChatGPT 中创建项目（Project），在项目里开始新聊天，或将已有聊天移入项目。
2. 点击 **Export → Export All → Select Project**，选中要导出的项目，再点击 **Select All**。
3. 选择 **JSON (ZIP)** 格式，将图片设为保存为独立文件，然后点击 **Export**。以下假设下载的文件名为 `export.zip`。使用便携版时，将命令中的 `chatgpt-to-ob-canvas` 换成 `.\chatgpt-to-ob-canvas.exe`。

**Text Mode** 适合直接在画布上阅读。转换后，把整个 `output` 目录放入 Vault，在 Obsidian 中打开 `chatgpt-to-ob-canvas.canvas`。

```console
chatgpt-to-ob-canvas export.zip -o output
```

**File Mode** 适合将卡片作为独立笔记编辑。先在 Obsidian 中创建或打开一个 Vault。假设当前目录下的 `MyVault` 就是这个 Vault，下面的命令会将 Canvas、笔记和附件写入其中的 `Imports/ChatGPT` 子目录。

```console
chatgpt-to-ob-canvas export.zip --mode file -o MyVault/Imports/ChatGPT --vault-prefix Imports/ChatGPT
```

在 Obsidian 中打开 `Imports/ChatGPT/chatgpt-to-ob-canvas.canvas`，即可沿着连线阅读或打开对应笔记。

转换时，警告会立即显示在终端。要同时保存这些警告，可运行 `chatgpt-to-ob-canvas export.zip -o output --write-log`。成功导出后，Canvas 旁的 UTF-8 文件 `chatgpt-to-ob-canvas.log` 会按发生顺序保留警告原文。例如，可以在日志中核对某张上传图片匹配到了哪个文件，以及匹配的依据。没有警告时，日志只有一行 `Warnings: 0`。

## Tips

### 如何在 Obsidian 中隐藏 Canvas 卡片中顶部的 YAML？

1. 在 Obsidian 中打开 **设置 → 外观（Appearance）**。
2. 滚动到页面底部的 **CSS 代码片段（CSS snippets）**，点击文件夹图标。
3. 在打开的文件夹中新建 `canvas-hide-yaml.css`，粘贴以下代码并保存。

   ```css
   /* Hide Properties when a card is unfocused or selected */
   .canvas-node {
       --metadata-display-reading: none;
   }
   
   /* Hide Properties in edit mode */
   .mod-inside-iframe {
       --metadata-display-editing: none;
   }
   ```

参考 [Obsidian 论坛讨论](https://forum.obsidian.md/t/allow-users-to-view-note-properties-when-inserted-into-a-canvas/67231/10)及[包含 CSS 示例的回复](https://forum.obsidian.md/t/allow-users-to-view-note-properties-when-inserted-into-a-canvas/67231/11)。
