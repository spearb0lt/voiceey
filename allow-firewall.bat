@echo off
rem Lets phones on your Wi-Fi reach Voiceey (TCP port 8000, Private networks only).
rem Asks for administrator rights.
net session >nul 2>nul || (
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)
set "PORT=%VOICEEY_PORT%"
if not defined PORT set "PORT=8000"
netsh advfirewall firewall delete rule name="Voiceey" >nul 2>nul
netsh advfirewall firewall add rule name="Voiceey" dir=in action=allow protocol=TCP localport=%PORT% profile=private
echo.
echo Done. If your phone still can't connect, set this Wi-Fi network to "Private"
echo in Windows Settings ^> Network ^& internet ^> Wi-Fi ^> (your network).
pause
