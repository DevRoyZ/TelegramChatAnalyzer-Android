[app]
title = Telegram Chat Analyzer
package.name = telegramchatanalyzer
package.domain = org.local
source.dir = .
source.include_exts = py,txt,kv,png,ttf
version = 1.2.1
requirements = python3,kivy,telethon,pyaes,rsa,pyasn1,openpyxl,et_xmlfile,pyjnius
orientation = portrait
android.permissions = INTERNET
android.api = 35
android.minapi = 29
android.archs = arm64-v8a
android.allow_backup = False
[buildozer]
log_level = 2
