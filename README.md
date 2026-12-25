# KathaAI All-in-One (App + Free Human Voices)

Is ek zip mein aapka poora KathaAI Audiobook & Comic App (`index.html`) aur Free Edge-TTS Human Voice Server (`server.py`) dono saath mein hain — koi API key nahi chahiye!

## Render.com par Deploy (Free)
1. Is zip ko unzip karein aur saari files GitHub ke ek naye repository mein upload kar dein.
2. Render.com par GitHub se login karein -> New + -> Web Service -> apna repo select karein.
3. Build Command: `pip install -r requirements.txt`
4. Start Command: `uvicorn server:app --host 0.0.0.0 --port $PORT`
5. Instance Type: `Free` -> Deploy Web Service par click karein.
6. Live link kholein aur Madhur (Male) + Swara (Female) human voices ke saath Audiobook aur Comics sunein!
