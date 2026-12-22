# Cable-AI-Assistant-

## CableDesk for Vijayawada

An English terminal desk with a Telugu telephone intake flow for a small cable TV office. Python 3.10+ and SQLite are sufficient for the demo and webhook server. No pip install is needed unless you want to generate AI4Bharat voice clips. Run commands from the extracted CableDesk folder. Use a UTF-8 terminal with a Telugu font.

## Try it in two minutes

On a Mac open Terminal, type `cd ` with a space, drag the extracted CableDesk folder onto Terminal and press Return.

```sh
python3 --version
python3 desk.py demo
python3 desk.py list
python3 desk.py show VJA-00001
open sandbox/tickets.xlsx
```

The scripted synthetic call changes a landmark, confirms the corrected details, prints a simulated WhatsApp message, records completion and writes a workbook. Each rerun creates another sample. The final command is macOS-specific. On other systems open the workbook in Excel or LibreOffice. The demo displays the spoken script as text. It uses no microphone, voice provider or network.

Run `python3 desk.py call` for an interactive simulation. Enter one answer per turn. Try “No signal”, “Demo”, “9000000000”, “12 Demo Lane”, “Patamata” and “Demo Park”. Use synthetic data only. Type 2 to correct, 6 to choose the landmark, then enter a replacement. Type 1 to confirm. To close an open sample, substitute the printed ID below.

```sh
python3 desk.py done VJA-00002 --by Demo
python3 desk.py export
```

## Office workflow

The server always uses office/. All desk commands default to sandbox/ unless you add --office. Use one persistent working directory and one server process. Do not edit the generated workbook. SQLite is authoritative.

| Task | Terminal command |
|---|---|
| Review open jobs and dispatch states | `python3 desk.py list --office` |
| Display a message for manual forwarding | `python3 desk.py show VJA-00001 --office` |
| Record a verified repair manually | `python3 desk.py done VJA-00001 --office --by TechnicianName` |
| Rebuild office/tickets.xlsx | `python3 desk.py export --office` |
| Requeue after verifying non-delivery | `python3 desk.py retry VJA-00001 --office` |

The caller hears an AI introduction and a notice about sharing details. Questions cover issue, name, Indian mobile callback, house/street, locality and landmark. “None” is acceptable for an absent landmark. The assistant reads everything back and accepts అవును or 1 to save and కాదు or 2 to correct. Fields are numbered 1–6 in that order. The caller can correct repeatedly before confirmation. The ticket number is read aloud. Four consecutive invalid or silent turns end the call without a ticket.

This uses AI speech recognition and synthesis with a controlled dialogue. Free-text fields preserve the caller’s words. They are limited to 160 characters each and are not semantically validated. Use keypad digits if speech recognition mishears a number. The command vocabulary is limited. There is no open-ended question answering, live human transfer or automatic matching of repeat calls.

## Connect an inbound line later

1. Confirm an approved inbound route with the office carrier and Twilio before buying anything. [Twilio's India availability notice](https://help.twilio.com/articles/22550748886043) says local and mobile Indian numbers are unavailable. The existing number cannot simply be entered here. Ask whether the office PBX can route incoming calls to a Twilio SIP Domain configured for Programmable Voice. Confirm caller routing, local rules, cost and fallback with both providers. A different provider would require an adapter.
2. Set environment variables through your service manager or private shell. CableDesk does not read .env files. Set BASE_URL to an HTTPS origin such as https://desk.example.invalid without a trailing slash, path or explicit port. Set TWILIO_AUTH_TOKEN to the matching account auth token. Start with DISPATCH=manual. For automatic delivery configure one of the modes below before starting.
3. Run `python3 desk.py serve`. Put a managed HTTPS reverse proxy in front of 127.0.0.1:8080. Expose only POST /voice/ followed by digits, POST /wa for messaging, and GET /audio/ for pre-rendered clips. Preserve paths, form body, Authorization and X-Twilio-Signature. Disable body logging, enforce size/rate limits and timeouts, and keep the source and storage directories private. Do not expose Python's development HTTP server directly.
4. Point the incoming Voice webhook to BASE_URL/voice/0 using HTTP POST, replacing BASE_URL with the actual origin. Use no query string. Configure a carrier fallback to the staffed line. The adapter verifies the signature against the configured public URL and form values. Test on a controlled staging line before switching office calls.
5. [Twilio Gather](https://www.twilio.com/docs/voice/twiml/gather) uses googlev2_long with te-IN, two seconds of speech silence and keypad input for number and decisions. Check the [Google language table](https://docs.cloud.google.com/speech-to-text/docs/speech-to-text-supported-languages) and [Twilio voices](https://www.twilio.com/docs/voice/twiml/say/text-speech) for account and region availability. Default speech uses Google.te-IN-Standard-C. Verify names, digit pronunciation, pauses, noisy calls and local place names with Telugu speakers. Provider usage can incur charges.

## WhatsApp options

**Existing ordinary group.** I found no documented way to attach a pre-existing app group to this API. Keep DISPATCH=manual, copy the show command's output to the group, and record the technician's reply with done. The manual state identifies the route and does not prove forwarding. No WhatsApp Web scraping or personal session is used.

**Automatic direct assignment.** Set DISPATCH=direct. Get a WhatsApp Business Platform number through 360dialog and technician opt-in. Obtain approval for an English template with seven positional text parameters in this order. Example body for review follows.

> Cable repair {{1}} in Vijayawada. Issue {{2}}. Customer {{3}}. Callback {{4}}. Address {{5}}. Area {{6}}. Landmark {{7}}. Reply directly to this message with DONE or send DONE followed by the ticket ID.

Set WA_TEMPLATE to the approved name and WA_LANG to its exact language code (default en). Set ROUTES to a JSON object mapping exact locality aliases to international digit strings, with a required * supervisor fallback. Example placeholders below must be replaced. Match is case-insensitive and trims surrounding whitespace. Include common Telugu and English variants. Longer spoken phrases fall back to the supervisor.

```json
{"పటమట":"<technician digits>","patamata":"<technician digits>","*":"<supervisor digits>"}
```

**Automatic group dispatch.** Set DISPATCH=group, GROUP_ID to the ID returned when creating a supported API group, and TECHS to comma-separated authorized WhatsApp sender IDs with country codes, digits only and no spaces. [360dialog Groups](https://docs.360dialog.com/docs/messaging/groups) describes Official Business Account eligibility, invite-based membership and an eight-participant limit. Check current account eligibility, message windows and policy with the provider. This mode sends free-form text and requires permission to do so. Use direct templates when policy requires templates.

**Both automated modes.** Set D360_KEY to the number's API key. Set WA_BASIC to username:password with a unique random password of at least 24 characters. Configure 360dialog's number webhook to POST to BASE_URL/wa with the Authorization header containing Basic followed by a space and base64 of that exact username:password. Confirm custom header support before enabling. Use a dedicated number and protect this shared secret. See [templates](https://docs.360dialog.com/docs/resources/templates/sending-template-messages), [group messages](https://docs.360dialog.com/docs/messaging/groups/messaging-api) and [incoming webhooks](https://docs.360dialog.com/partner/messaging/sending-and-receiving-messages/receiving-messages-via-webhook).

Technicians should quote the original dispatch and reply DONE, or send a standalone DONE VJA-00001 using the actual ID. A bare unquoted DONE is ignored. Direct replies must come from the assigned recipient. Group replies require the configured group and an allowed sender. Only the first completion is recorded. Check unmatched replies manually. Drain pending jobs before changing sender, group, template or route mode. Existing tickets keep their route and direct recipient.

## Optional AI4Bharat Telugu voice

The [Indic Parler-TTS model card](https://huggingface.co/ai4bharat/indic-parler-tts) lists Telugu and recommends Lalitha and Prakash. Review and accept the gated access conditions using your own Hugging Face account. Model files are excluded. Use a separate Python 3.11 environment on a machine with adequate memory and disk for PyTorch and model weights. A CUDA GPU is preferable. This script falls back to CPU on Macs, which can be slow. Memory and speed were not benchmarked. Choose a compatible PyTorch build for the machine. The following optional steps require internet access and Git.

```sh
python3.11 -m venv .venv-voice
source .venv-voice/bin/activate
python -m pip install torch soundfile sentencepiece 'huggingface_hub[cli]' git+https://github.com/huggingface/parler-tts.git
hf auth login
python render_voice.py
deactivate
```

If the installed client uses the older CLI, use `huggingface-cli login`. Authenticate only on the rendering machine with a read token. Review the upstream dependency versions and pin a tested commit before production. The renderer uses separate description and text tokenizers and writes eight PCM WAV files to audio/. Listen to each file before enabling. Copy only the approved audio directory to the server and set TTS=indic. Serve these public clips at the configured HTTPS origin. Restart after configuration changes. Regenerate if prompts change.

The fixed greeting, questions and correction menu use matching WAV files via Play. Missing local files, retry phrases, dynamic customer readbacks and ticket numbers use Twilio Say. Voices can differ. An unreachable public clip can interrupt a call, so verify HTTPS access or unset TTS. The offline demo always remains text-only.

## Reliability and privacy

Confirmation commits one ticket per CallSid with dispatch state and an Excel refresh flag in one SQLite transaction. Replayed turns return the latest response. Separate workers poll about once a second. Delivery and workbook replacement are independent and may finish at different times. Keep Excel closed if it blocks replacement. Export errors roll back the refresh flag change and the worker retries. Large exports hold a database write lock, so monitor latency and archive older records as volume grows.

Pending messages survive restart. HTTP 429 backs off for 30, 60, 120, 240 and 480 seconds before a sixth attempt. Timeouts, other errors, interrupted sends and matched failed delivery notifications go to review. Accepted means a provider ID was returned, without proof of delivery. Check the provider console before retrying to avoid duplicate dispatch. An early webhook before the ID is saved can be missed. Check open jobs and review states each shift. Exactly-once external delivery cannot be guaranteed.

Use an access-controlled service account, encrypted storage and encrypted backups. SQLite, Excel and provider systems may contain personal details, including partial calls. No audio is recorded by this application. There is no automatic purge or local role system. Establish retention and deletion procedures, restrict technician access, review provider processing and obtain appropriate consent before handling real calls. Back up office/ with the service stopped. Test restoration separately. Never commit secrets, generated data or recordings.

## Verification

```sh
python3 -m unittest -v
TEST_LOOPBACK=1 python3 -m unittest -v
```

The default suite uses in-memory HTTP and skips one optional socket test. The second command includes a temporary loopback listener. Tests cover confirmation races, correction, invalid numbers, silence, XLSX failure recovery, durable sending state, throttling, mocked template and group payloads, authenticated requests, authorized completion and mocked model rendering. No paid provider, gated weights, actual audio quality, handset, production webhook or carrier route was tested.
