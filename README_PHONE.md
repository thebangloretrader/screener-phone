# Screener on your phone (read-only, refreshed twice a day)

What it shows: Holdings (with the group buttons), the RS lists of each section (with Emerging leaders) and US Tech. Every table sorts (tap a heading) and filters (the box under each heading). It cannot place orders.

The PC runs `export_snapshot.py` twice a day. It reads both programs, encrypts everything with your passphrase and pushes ONE file (`data.enc.json`) to a GitHub Pages site. The phone downloads that file, decrypts it on the phone and keeps the last copy, so it opens offline too.

## One-time setup (about 10 minutes)

1. Install the one extra package:
```
cd D:\zerodha_algo_trader
pip install cryptography
```
2. On github.com create a NEW repository named `screener-phone` (it must be Public: GitHub Pages is free only for public repositories. That is safe here because the data file is encrypted, but see "Passphrase" below). Then:
```
cd D:\zerodha_algo_trader
cd phone_app
git init
git add .
git commit -m "phone app"
git branch -M main
git remote add origin https://github.com/YOUR_GITHUB_NAME/screener-phone.git
git push -u origin main
```
   On GitHub: the repository's Settings, then Pages, then "Deploy from a branch", branch `main`, folder `/ (root)`. After a minute the site is at `https://YOUR_GITHUB_NAME.github.io/screener-phone/`.
3. Create the settings file `D:\zerodha_algo_trader\phone_app\export_config.json` (it stays on this PC; git ignores it):
```
{"passphrase": "choose a long phrase of 16 or more characters"}
```
4. With the main screener (port 5011) and RS Emerging (port 5013) running, make the first snapshot:
```
cd D:\zerodha_algo_trader
cd phone_app
python export_snapshot.py --push
```
   It prints how many holdings and RS lists it wrote. If one program is off, that part is skipped and its previous copy is kept.
5. On the phone: open the Pages address in Chrome, type the passphrase once, then menu, "Add to Home screen". (Needs no Tailscale.)

## Every day, by itself (Windows Task Scheduler)
```
cd D:\zerodha_algo_trader
schtasks /Create /SC DAILY /ST 16:30 /TN "ScreenerPhone1630" /TR "cmd /c cd /d D:\zerodha_algo_trader\phone_app && python export_snapshot.py --push >> export.log 2>&1"
schtasks /Create /SC DAILY /ST 08:15 /TN "ScreenerPhone0815" /TR "cmd /c cd /d D:\zerodha_algo_trader\phone_app && python export_snapshot.py --push >> export.log 2>&1"
```
16:30 is after the Indian close; 08:15 picks up the US close you already see in the morning. The PC must be on and the two programs running at those times. The page header shows "as of ..." and turns red when the data is more than 36 hours old. Problems are written to `phone_app\export.log`.

## Passphrase
The encrypted file is public on the internet, so anyone could try to guess the passphrase offline. Use a long, unusual phrase (16+ characters, not a word or date you use elsewhere). The program refuses fewer than 12. To change it, edit `export_config.json`, run the export again, and type the new one on the phone when asked.

## Remove it
Delete the GitHub repository (the site disappears) and `schtasks /Delete /TN "ScreenerPhone1630" /F` (and the 0815 one).
