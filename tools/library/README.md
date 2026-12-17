# Import ebooks on Windows

Start with a trusted collection of DRM-free text ebooks. Supported extensions are EPUB, AZW3, MOBI, AZW and PRC. PDFs, CBZ, KFX, DRM-protected titles and image-heavy books are skipped. Reading Room reflows plain text and supports a limited Latin character set. It does not reproduce complex layouts or inline illustrations.

## 1. Prepare the computer

Install [Calibre](https://calibre-ebook.com/download_windows), [Python 3](https://www.python.org/downloads/windows/) and [Android SDK Platform Tools](https://developer.android.com/tools/releases/platform-tools). Put adb on your PATH. Open PowerShell in the extracted repository.

```powershell
py -m pip install Pillow
adb devices
```

Connect one Quest with Developer Mode and USB debugging enabled. Accept the debugging prompt inside the headset. Install and launch Reading Room at least once. If Calibre is outside its usual installation folder, set `$env:CALIBRE_DIR` to the folder containing ebook-meta.exe and ebook-convert.exe.

## 2. Organize the books

Use two levels of folders beneath the root you pass to the script. Files directly under the root or immediately inside a genre are ignored.

```text
D:\Books\
  Classics\
    Jane Austen\
      Persuasion.epub
  Science Fiction\
    H. G. Wells\
      The Invisible Man.epub
```

The first folder supplies the genre. The second is the fallback author if the ebook has no author metadata. Duplicates with the same title and author are combined. Keep paths stable because reading progress uses an identifier derived from the source path.

## 3. Check before syncing

```powershell
.\tools\library\push_library.ps1 -Ebooks "D:\Books" -BuildOnly
Get-Content .\library\skipped.txt
```

Compare the printed book count with your collection. No files are sent in this mode. If the count is zero, check the folder layout and extensions. For a large library, allow time and disk space for Calibre to convert each book.

## 4. Back up and sync

The first import hides the bundled demo. Each later sync replaces the previous catalog, covers and texts. The script stops the app before switching files. Return any open book first. If you already have an imported collection, back it up to a separate folder outside this repository.

```powershell
adb pull /sdcard/Android/data/com.aveycole.readingroom/files/library "$HOME\ReadingRoomBackup"
```

Run the import with your entire desired collection, then reopen the app.

```powershell
.\tools\library\push_library.ps1 -Ebooks "D:\Books"
```

The device receives only catalog.bin, covers.bin and texts.bin. The importer leaves progress.bin alone. If a transfer is interrupted, reconnect and rerun the same command before launching the app. The local library and library_work directories contain private files. Keep them out of version control and shared archives. You can remove these generated directories after a successful sync. Your source ebooks are never changed.
