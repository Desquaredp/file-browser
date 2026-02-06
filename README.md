# File Browser

A web-based disk usage explorer for finding and cleaning up large files and directories. Built with Flask.

![Python](https://img.shields.io/badge/python-3.8+-blue)

## Features

- **Directory view** — Browse directories with recursive size calculations, displayed as size bars
- **Flat files view** — Paginated list of all files across subdirectories, sorted server-side
- **Sort by size** — Find the biggest space hogs instantly
- **Bulk delete** — Checkbox selection with confirmation dialog for deleting files and entire directories
- **Fast loading** — Directory listing loads instantly; sizes are calculated asynchronously in the background
- **Smart filtering** — Skips junk directories (`node_modules`, `.git`, `.cache`, etc.) and hides files under 1KB

## Setup

```bash
# Clone the repo
git clone https://github.com/Desquaredp/file-browser.git
cd file-browser

# Create virtual environment
python3 -m venv env

# Activate it
source env/bin/activate

# Install dependencies
pip install flask
```

## Usage

```bash
# Make sure the virtual environment is activated
source env/bin/activate

# Run the app
python app.py
```

Open [http://localhost:5050](http://localhost:5050) in your browser. It defaults to your home directory.

### URL Parameters

| Parameter | Default | Description |
|-----------|---------|-------------|
| `dir`     | `~`     | Directory to browse |
| `hidden`  | `0`     | Set to `1` to show hidden files/dirs |
| `sort`    | `size`  | Sort by `name`, `size`, `modified`, or `type` |
| `order`   | `desc`  | Sort direction: `asc` or `desc` |

### Views

- **Directories** (`/`) — Shows immediate children with recursive sizes. Click a folder to drill in.
- **All Files** (`/files`) — Flat recursive file listing with pagination. Configurable depth.

## Tech Stack

- Python / Flask
- Vanilla HTML/CSS/JS (no build step)
- `du` for fast recursive directory size calculation
