# סרטון מכתוביות שהופקו באלף בוט

מסלול מקומי ונפרד מהממשק הקיים. נדרשים קובץ MP3 ושני קובצי SRT ב־UTF-8: השיר בשפת המקור והתרגום לעברית. הכלים לא פונים לאלף בוט או לשירות אחר. שמרו את קובצי השיר, הכתוביות והפלט מחוץ לריפו.

## התקנה

נדרשים Python 3.10 ומעלה, Pillow עם RAQM, וכן FFmpeg עם `libx264`, `ffmpeg` ו־`ffprobe` ב־PATH. במסלול הזה אין צורך ב־ImageMagick או במפתח API.

```powershell
python -m pip install Pillow
python -c "from PIL import features; assert features.check('raqm')"
```

## הרצה

הריצו משורש הריפו. בדוגמה, `../song-work` היא תיקייה פרטית קיימת מחוץ לריפו.

```powershell
ffprobe -v error -show_entries format=duration -of default=noprint_wrappers=1:nokey=1 ../song-work/song.mp3
python song_subtitler/align_watch.py --source ../song-work/original.srt --target ../song-work/translation.srt --duration 180.5 --out ../song-work/aligned
python song_subtitler/render_watch.py --audio ../song-work/song.mp3 --source ../song-work/aligned/source.srt --target ../song-work/aligned/hebrew.srt --title "שם השיר" --artist "שם האמן" --output ../song-work/song.mp4
```

החליפו את `180.5` במשך האודיו בפועל בשניות. השתמשו בתיקיית יישור חדשה לכל שיר ובשם MP4 שטרם נוצר.

* היישור מבוסס על חפיפה בזמן ולא על מספרי שורות. הוא עשוי לאחד שורות סמוכות. עברו על `alignment.json`, במיוחד על `flags`: שורות שלא נמצא להן זוג לא ייכנסו לסרטון. אם נדרש תיקון, ערכו את שני קובצי ה־SRT המיושרים ושמרו על מזהים וזמנים זהים. התאמה בזמן אינה בדיקה של התרגום עצמו.
* אם קובצי הכתוביות כבר תואמים אחד־לאחד, אפשר לדלג על היישור ולהעביר אותם ישירות לפקודת הווידאו.
* הווידאו נוצר ב־720p וב־25fps, עם המקור מעל התרגום. הפתיח מופיע עד הכתובית הראשונה. הרקעים נטענים מ־`assets/backgrounds/songs` והגופנים מ־`assets/fonts` שבריפו, ללא תלות בתיקיית ההרצה. `--assets` מאפשר לבחור תיקיית נכסים אחרת.
* בדיקות היישור: `python -m unittest discover -s song_subtitler -p test_align_watch.py`.
