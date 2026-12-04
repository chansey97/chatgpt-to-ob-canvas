[简体中文](./README.md) | [English](./README.en.md)

Use https://github.com/chansey97/obsidian-chatgpt-to-canvas instead.

# chatgpt-to-ob-canvas

Convert chats saved with ChatGPT Exporter into an Obsidian Canvas on your own computer. Start at a root card and follow the connections to see how a single question led to different replies and conversation branches.

## Features

- **Shared history appears once.** When several chats branch from the same conversation, their shared questions and replies appear only once on the canvas.
- **Each question and reply gets its own card.** Follow the connections from any card to see how the conversation continued.
- **Branches run from left to right in time order.** Root cards are arranged by creation time, as are branches from the same parent card.
- **Connections show what changed.** An `edit` leads to a revised question, a `retry` leads to a regenerated reply, and a `branch` marks where a separate chat began.
- **Cards show local time.** The timestamp above each card’s heading uses your system’s time zone.
- **Hidden tool calls can be expanded.** Tool calls are collapsed by default. Expand one to read its contents.
- **Image prompts can be inspected.** If the export includes a gpt-image prompt, expand the image-generation tool call on the reply card to read it.

## Usage

### Prerequisites

1. Install the [Tampermonkey browser extension](https://www.tampermonkey.net/).
2. Use Tampermonkey to install and enable the [ChatGPT Exporter userscript](https://github.com/pionxzh/chatgpt-exporter).
3. Install [Obsidian](https://obsidian.md/download) to open the generated canvas.

### Installation

**Windows x64 portable build**

Download `chatgpt-to-ob-canvas-x64.zip` from [Releases](https://github.com/chansey97/chatgpt-to-ob-canvas/releases) and extract the entire archive. The portable build includes Python. Open PowerShell in the folder containing the executable and run `.\chatgpt-to-ob-canvas.exe --help` to see the available options.

**Install from source**

Download or clone this repository. From its root directory, run the following command with Python 3.11 or later.

```console
python -m pip install .
```

### CLI arguments

| Argument | Purpose |
| --- | --- |
| `INPUT` | Required. A JSON ZIP archive from ChatGPT Exporter or the directory where you extracted it. |
| `-o DIR`, `--output DIR` | Write to a new or empty directory. Defaults to `output`. |
| `--mode {text,file}` | `text` embeds the card contents in the canvas (default). `file` writes a separate Markdown file for each card. |
| `--vault-prefix PATH` | In File Mode, the path from the Obsidian vault root to the output directory. Omit it when writing directly to the vault root. |
| `--write-log` | Save a warning log next to the canvas. Available in both modes and off by default. |
| `-h`, `--help` | Show command-line help. |
| `--version` | Show the version number. |

### Typical workflow

1. Create a project in ChatGPT. Start new chats in the project or move existing chats into it.
2. Click **Export → Export All → Select Project**, choose your project, then click **Select All**.
3. Choose **JSON (ZIP)**, set images to be saved as separate files, and click **Export**. The examples below assume the downloaded file is named `export.zip`. For the Windows portable build, use `.\chatgpt-to-ob-canvas.exe` in place of `chatgpt-to-ob-canvas`.

**Text Mode** embeds the conversation directly in the canvas. After conversion, move the entire `output` directory into your vault and open `chatgpt-to-ob-canvas.canvas` in Obsidian.

```console
chatgpt-to-ob-canvas export.zip -o output
```

**File Mode** lets you edit each card as a separate note. First create or open a vault in Obsidian. If `MyVault` is your vault folder in the current directory, this command writes the canvas, notes, and attachments to its `Imports/ChatGPT` subfolder.

```console
chatgpt-to-ob-canvas export.zip --mode file -o MyVault/Imports/ChatGPT --vault-prefix Imports/ChatGPT
```

Open `Imports/ChatGPT/chatgpt-to-ob-canvas.canvas` in Obsidian to follow the conversation or open individual notes.

Warnings appear in the terminal as they occur. To save a copy, run `chatgpt-to-ob-canvas export.zip -o output --write-log`. On success, the UTF-8 file `chatgpt-to-ob-canvas.log` next to the canvas lists the warnings in the same order. For example, you can look up which file the tool matched to an uploaded image and why. A log with no warnings contains a single line, `Warnings: 0`.

## Tips

### How do I hide the YAML properties at the top of Canvas cards?

1. In Obsidian, open **Settings → Appearance**.
2. Scroll down to **CSS snippets** and click the folder icon.
3. Create a file named `canvas-hide-yaml.css` in that folder, paste in the following CSS, and save it.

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

See the [Obsidian forum discussion](https://forum.obsidian.md/t/allow-users-to-view-note-properties-when-inserted-into-a-canvas/67231/10) and the [reply with the CSS snippet](https://forum.obsidian.md/t/allow-users-to-view-note-properties-when-inserted-into-a-canvas/67231/11).
