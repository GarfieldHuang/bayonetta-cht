# Bayonetta（魔兵驚天錄，2017 Steam 版）繁體中文化

給 PC 版 Bayonetta 初代（Steam AppID 460790）用的非官方繁體中文補丁。

> 狀態：遊戲內的文字已全部翻完，可以安裝。已在遊戲中確認能顯示中文，但尚未全程通關校對，看到問題歡迎開 issue 附截圖。

## 翻譯範圍

- 已翻譯：劇情字幕、教學、選單說明、道具與招式說明、書籍與筆記、敵人檔案、成就說明
- 保留英文：人名、武器與招式名稱、天使與惡魔名稱、配樂曲名
- 沒有翻譯：做成圖片的文字（例如標題畫面和部分選單標題）

從英文重新翻譯，使用台灣用語，不取用其他漢化組的譯文。補丁取代的是英文文字，遊戲的字幕（Subtitle）請選 English。

## 安裝

需要 Python 3.11 以上，以及大約 500 MB 的硬碟空間。

1. 安裝套件：

   ```
   pip install pillow numpy
   ```

2. 關閉遊戲，在本專案資料夾執行（路徑換成自己的遊戲位置）：

   ```
   python tools/build.py --install "C:\Program Files (x86)\Steam\steamapps\common\Bayonetta"
   ```

原始檔會備份成 `data\data13.cpk.zh_backup`。字型依序使用系統裡的 Noto Serif TC、微軟正黑體粗體，也可以用 `--font` 指定字型檔。

## 還原英文

```
python tools/build.py --restore "C:\Program Files (x86)\Steam\steamapps\common\Bayonetta"
```

也可以用 Steam 的「驗證遊戲檔案完整性」。

## 修改譯文

譯文在 `translations/*.tsv`，每行是「英文原文的雜湊值、Tab、譯文」。改完後重新執行安裝指令即可；只想檢查、不想動到遊戲時，把 `--install` 換成 `--check`。

- `|`：換行
- `{8053}` 這類標記是按鍵圖示或控制碼，數量必須和原文相同

本專案不含任何遊戲檔案，與 SEGA、PlatinumGames 無關。Bayonetta 是 SEGA 的商標。
