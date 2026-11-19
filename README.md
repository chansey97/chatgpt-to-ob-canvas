# chatgpt-to-ob-canvas

把 ChatGPT Exporter 导出的聊天转换成 Obsidian Canvas。每个提问和回答各占一张卡片，分支聊天的公共历史只显示一次。连线上的 `edit`、`retry` 和 `branch` 分别表示编辑提问、重新生成回答和创建分支。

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

## 运行测试

安装项目后，在仓库根目录运行 `python -m unittest discover -v`。测试使用 `samples/` 下的导出包和临时目录。
