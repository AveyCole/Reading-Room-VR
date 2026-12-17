# Reading Room Companion

Bring your own DRM-free books into **Reading Room VR** on Meta Quest. The free desktop companion lets you choose books or folders, preview covers, edit shelf genres and add titles over USB. Your books stay on your computer and headset.

[**Download for Windows x64**](https://github.com/AveyCole/Reading-Room-VR/releases/latest/download/ReadingRoom-Companion-Windows.zip) · [**Download for Apple Silicon Mac**](https://github.com/AveyCole/Reading-Room-VR/releases/latest/download/ReadingRoom-Companion-Mac.zip) · [Quest support](https://aveycole.github.io/reading-room-vr/support.html)

The headset app is sold separately on the Meta Horizon Store. It includes three novels you can read without a computer. This repository contains only the companion and import tools.

## Setup

1. Install Reading Room VR on Quest and open it once. Enable Quest Developer Mode and USB debugging.
2. Download and extract the companion ZIP. On Windows keep the entire folder together and launch **Reading Room Companion.exe**. On an Apple Silicon Mac move **Reading Room Companion.app** to Applications. The Windows build is unsigned and the Mac build is ad hoc signed without Apple notarization. Your OS may request approval.
3. Download and extract [Android SDK Platform Tools](https://developer.android.com/tools/releases/platform-tools) for your computer. If the companion cannot find them, click **Locate ADB** and select **adb.exe** on Windows or **adb** on Mac.
4. Connect one Quest with a USB data cable and accept the debugging prompt in the headset. Wait for **Quest connected**.

## Add books

Choose **Add books** or **Add folder**. EPUB conversion is built in. Install [Calibre](https://calibre-ebook.com/download) in its default location for MOBI, AZW, AZW3, PRC or some complex EPUBs. No Python installation is needed. Choose trusted, DRM-free text books. PDFs, inline illustrations and complex layouts are unsupported. The reader uses a limited Latin character set.

Select a title to check its cover and edit its shelf genre. **Remove** only clears selected items from the queue. Return your open book on Quest before clicking **Add to Quest**. Confirm to close the reader and back up its existing imported library on this computer. Keep the headset connected until transfer finishes.

Your first import hides the three included novels. Later transfers add to the imported library, skip duplicates and preserve existing book IDs and progress. **Backups** opens the local backup folder. Keep these copies private. Backups include existing imported files and progress where present, and exclude the built-in demo.

## Older script

[Windows PowerShell guide](tools/library/README.md). The older script **replaces** the complete imported catalog. Use the desktop app above to add individual books.
