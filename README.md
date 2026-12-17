# Reading Room VR · Windows ebook importer

[**Download the Windows importer (ZIP)**](https://github.com/AveyCole/Reading-Room-VR/releases/latest/download/ReadingRoom-Windows-Importer.zip) · [Setup and transfer instructions](tools/library/README.md) · [Quest support](https://aveycole.github.io/reading-room-vr/support.html)

Reading Room VR comes with three novels on Quest. Use this optional Windows PowerShell tool to bring your own DRM-free EPUB, MOBI, AZW, AZW3 and PRC books into the room. It converts them to reflowable text and transfers your library over USB. PDFs, complex layouts and inline illustrations are unsupported.

1. Install Reading Room VR from the Meta Horizon Store and open it once. The Quest app is distributed separately.
2. Download the ZIP on Windows, extract it, and open **START-HERE.md**. You need Calibre, Python 3 with Pillow, Android Platform Tools, a USB data cable and Quest Developer Mode with USB debugging.
3. Arrange your books by genre and author. Follow the guide to preview the conversion with **-BuildOnly** before sending anything.

**Each sync replaces the imported collection.** Back up the headset library first and include all books you want to keep. The importer leaves the reading progress file in place. Your source ebooks stay on your PC.
