# Codeiish News

Robot-e Telegram ke too group ba mention, khabar-haye jadid-e barname-nevisi va technology ro az 20 site jam mikone va mifreste.

- Har group hafeze-ye khodesh ro dare: har bar faghat khabar-hayi miad ke ghablan nafrestade.
- Khabar-haye 48 sa'at-e akhir, dar 4 daste: barname-nevisi, hoosh-e masnooi, amniat, technology.
- Har bar ta 40 khabar; age bishtar bood, mige chand ta moonde va ba mention-e ba'di mifreste.
- Too group: mention ya `/news`. Too chat-e khosoosi: har payami.

## Sehat-sanji-ye khabar

Rooye payam-e khabar reply kon va robot ro mention kon, ya benevis `/check matn-e khabar`. Mitooni ye titr az khabar-haye khode robot ro ham quote koni. Robot too web migarde va mige dorost, bakhshi dorost, nadorost ya ta'eed-nashode ast, ba kholase-ye farsi va link-e manabe.

- `ANTHROPIC_API_KEY`: az https://platform.claude.com . Bedoon-e in, sehat-sanji khamoosh ast.
- `FACTCHECK_CHATS`: id-ye group-haye mojaz. `/check` too group-e gheyr-e mojaz, id ro neshoon mide.
- `FACTCHECK_DAILY_LIMIT` (20): saghf-e rooz, baraye hame-ye group-ha ba ham. Ba har restart ya khab-e Render az sefr shoroo mishe, pas **hatman** too Claude Console (Limits) saghf-e kharj-e mahane bezar; saghf-e vaghei oon ast.
- `FACTCHECK_MODEL`: pishfarz `claude-sonnet-5-6`.

Matn-e khabar baraye barresi be Anthropic ferestade mishe.

## Sakht-e robot too Telegram

1. Be `@BotFather` dastoor-e `/newbot` bede. Esm: `Codeiish News`. Username bayad be `bot` khatm beshe, masalan `codeiishnewsbot`.
2. `/setprivacy` → robot → **Disable**. Bedoon-e in, Telegram mention-e sade ro be robot nemiresoone (faghat `/news` kar mikone).
3. **Ba'd az** marhale-ye 2 robot ro be group ezafe kon. Age ghablan toosh boode, dar biar va dobare ezafe kon.

`EXTRA_NAMES=codeiishnews` ba'es mishe `@codeiishnews` (bedoon-e `bot`) ham robot ro seda kone.

Ba privacy-ye khamoosh, robot hame-ye payam-haye group ro migire, vali matn-eshoon ro na zakhire mikone na log.

## Ejra rooye computer

`.env.example` ro be `.env` copy kon, `BOT_TOKEN` ro por kon, va age Telegram baste ast `TELEGRAM_PROXY` ro ham.

```powershell
cd codeiish-news-bot
.\.venv\Scripts\python -m app.main
```

Sakht az aval: `python -m venv .venv; .\.venv\Scripts\python -m pip install -r requirements-dev.txt`

Test-ha: `.\.venv\Scripts\python -m pytest`

## Ejra rooye server

Pooshe (bedoon-e `.venv`) ro copy kon, `.env` ro hamoonja besaz, ba'd `docker compose up -d --build`. Hich port-i baz nemikone va be nginx kari nadare.

Ba yek token faghat **yek ja** ejra kon: ya computer ya server.

## Ejra rooye Render

1. In pooshe bayad ye repo-ye GitHub bashe (bedoon-e `.env`; `.gitignore` jeloosh ro migire).
2. Too https://dashboard.render.com : **New → Blueprint**, repo ro entekhab kon. `render.yaml` baghiye ro tanzim mikone.
3. Vaghti `BOT_TOKEN` ro khast, token ro vared kon va **Apply** ro bezan.

Rooye Render robot khodesh be halat-e webhook mire (az `RENDER_EXTERNAL_URL`). Ba'd az oon, hamoon token ro rooye computer ejra nakon: webhook jeloye polling ro migire.

Plan-e raygan: ba'd az 15 daghighe bikari mikhabe, bidar shodan hodood-e 1 daghighe tool mikeshe, va hafeze-ye khabar-haye ferestade shode ba har khab pak mishe (khabar-e tekrari momkene biad).

## Ezafe kardan-e site

Ye khat ba adres-e RSS be `app/sources.py` ezafe kon. `filtered=True` yani faghat titr-haye marboot be software (`app/relevance.py`).
