# Voice typing in Paytm Flow

From the [practice overview](http://127.0.0.1:8797/?practice=1) choose **Try a sample voice note** to load the [fictional Hindi-English order](static/practice-order.wav). For your own speech, use **Speak an order** or **AI Order Desk → Voice typing**, then choose **Start recording** or **Choose audio**.

1. Play the preview. Audio stays in the browser until **Transcribe with Gemini**.
2. Choose the language as spoken or English translation. English is selected for order checks. Flow accepts up to 45 seconds. For audio files, use a browser-readable format such as WAV or MP3, up to 6 MiB.
3. Check every digit, name, date, fee term and negation. For this practice clip, compare **100 yellow cushion covers**, **USD 1,200**, **Meridian Home LLC** as both buyer and payer, **INV-042**, **15 January 2027**, and **seller pays bank charges**.
4. Edit the draft if needed and choose **Replace existing text** for the prefilled practice order. Use **Add to existing text** to keep a previous draft. Press **Read order** separately to run the normal payment checks.

A translation can introduce errors. Obtain buyer confirmation before relying on terms. Flow does not save a voice recording. Text you accept and save follows the usual workspace rules. Cancelling after transcription starts cannot retract audio already sent to Google. Use fictional or redacted material with permission.

## Server setup

The app uses a server-only `GEMINI_API_KEY` if set. On Windows, the fallback is a user-protected DPAPI file under the project’s ignored `.flow-data` folder. A new computer needs its own configuration.

To set or rotate the Windows key from the project root, run the following command in a terminal and enter the new key at the hidden prompt. Revoke any exposed key in Google AI Studio. Restart Flow if changing its environment.

```powershell
.\.flow-env\Scripts\python.exe -B PaytmFlow\voice_key.py
```

Use the [Gemini key management guide](https://ai.google.dev/gemini-api/docs/api-key) to restrict and rotate the key. Keep credentials and the data folder out of shared demos and archives. Gemini requests require internet access and may consume your account quota. Manual typing and local checks remain available when voice is unavailable.

Run the offline voice tests with the following command.

```powershell
.\.flow-env\Scripts\python.exe -B PaytmFlow\tests\test_voice.py
```
