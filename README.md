# Telegram Media Downloader

Desktop application for downloading and organizing media files from Telegram channels and chats.

## Features

* Telegram authentication and session management
* Download of media files from channels and chats
* Background processing using worker services
* Graphical user interface (GUI)
* Local file organization and storage
* Persistent session handling

## Project Structure

```text
.
├── data/
├── shared/
├── main_gui.py
├── worker_service.py
├── requirements.txt
└── ...
```

### Components

* **main_gui.py** – Main graphical user interface.
* **worker_service.py** – Handles background download operations.
* **shared/** – Shared modules and utilities.
* **data/** – Downloaded content and application data.

## Installation

Install dependencies:

```bash
pip install -r requirements.txt
```

## Usage

Run the application:

```bash
python main_gui.py
```

Authenticate with your Telegram account and configure the desired download settings through the graphical interface.

## Technologies

* Python
* Telegram API
* Background Workers
* Desktop GUI

## Author

Leonardo Felipe Stefaniszen Maiczuk
