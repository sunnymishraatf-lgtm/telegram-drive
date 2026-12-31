Telegram Drive

First-time setup:
1. Double-click telegram_drive.py. If it does not open, run setup.bat.
2. Create a bot with @BotFather on Telegram using /newbot.
3. Paste the bot token in the setup window. Never share the token in chat.
4. Create a private channel on Telegram.
5. Add the bot as an Administrator of the channel.
6. Send one message in the channel, for example: test.
7. Setup will detect the channel, send a test file, and start watching the Upload folder.

Daily use:
1. Run telegram_drive.py or start.bat and keep the window open.
2. Put a file in the Upload folder.
3. The file is sent to your private channel and moved to the Uploaded folder.
4. Files larger than 50 MB go to the Failed folder.
5. Press Ctrl+C in the window to stop.

Notes:
- This is for trying out. Do not keep the only copy of an important file here.
- config.json contains your bot token. Never share that file.
