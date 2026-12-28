# Coupn

Coupn turns Gmail promotions into a searchable dashboard. It can recover a code
printed in an image even if the email body never mentions it.

<img width="651" alt="Coupn dashboard" src="https://github.com/user-attachments/assets/0bad20d3-31c2-4752-9708-9054c1f1bae1" />

## How a refresh works

1. [Flask](backend/email/deep_search.py) fetches the three newest messages in
   Gmail’s Promotions category with read-only access. It checks the message
   body and runs [EasyOCR](backend/email/imageOCR.py) on images of at least 275 KiB.
2. [Gemini](backend/email/message_processing.py) extracts the store, category,
   offer, code, link and expiry from the combined text. Small images and text
   after the first OCR sentence can be missed. Check dates against the email.
3. The [dashboard](frontend/app/dashboard/page.tsx) upserts offers into Supabase
   by user, company and message. [Search](frontend/app/api/search/route.ts)
   returns matching row indices, so the UI shows the saved offers. Voice search
   uses Whisper for transcription and ElevenLabs for playback.

## Run locally

This is a single-user prototype. The local Flask service uses one Gmail account
across dashboard sessions. Use a test inbox and keep the service on localhost.
Email content goes to Gemini, queries and offer details go to OpenAI, and voice
replies go to ElevenLabs.

**Backend** — use Python 3.11 or 3.12. Enable the Gmail API, create a desktop
OAuth client and save its JSON outside the repository. Set the following in
`backend/.env`. Choose a Gemini model available to your account.

```dotenv
OAUTH2_CLIENT_SECRETS_FILE=/absolute/path/to/client.json
GOOGLE_API_KEY=
GEMINI_MODEL=
```

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
python -m unittest discover -s backend/email
python backend/email/deep_search.py
```

The first refresh opens Google consent on port 8080. The local cache lives at
`~/.config/coupn/gmail-token.json`. EasyOCR downloads its weights on first use.

**Database** — enable email sign-in in a fresh Supabase project and run this SQL.

```sql
create table public.promotions (
  id bigint generated always as identity primary key,
  user_id uuid not null references auth.users(id),
  company text not null,
  category text not null,
  promo_message text not null,
  promo_code text,
  expiration_date date,
  promo_link text,
  created_at timestamptz default now(),
  unique (user_id, company, promo_message)
);

alter table public.promotions enable row level security;
create policy "Manage own promotions" on public.promotions
  for all to authenticated
  using (user_id = auth.uid()) with check (user_id = auth.uid());
```

**Frontend** — set these in `frontend/.env.local`. The OpenAI key enables search.
The ElevenLabs key is only needed for spoken replies.

```dotenv
NEXT_PUBLIC_SUPABASE_URL=
NEXT_PUBLIC_SUPABASE_ANON_KEY=
OPENAI_API_KEY=
ELEVENLABS_API_KEY=
```

```sh
cd frontend
npm ci
npm run dev
```

Open [localhost:3000](http://localhost:3000), sign in and select **Refresh
Promotions** in the dashboard.
