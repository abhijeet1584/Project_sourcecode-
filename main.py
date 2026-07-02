"""
Pika-AI — main.py
Raspberry Pi Pico 2W · MicroPython 1.24+

Two buttons + three LEDs:
  LISTEN button → voice command / AI reply
  HOME   button → home screen (NTP clock)
  LED 1 (Red)   → GP2
  LED 2 (Green) → GP3
  LED 3 (Blue)  → GP4

Voice commands understood by the AI:
  "turn on red / green / blue"
  "turn off red / green / blue"
  "turn on all / turn off all"
  "toggle red / green / blue"

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
 WIRING
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

  ILI9341 Display  (SPI0)
  ┌────────────┬──────────┬──────────┐
  │ LCD Pin    │ Pico GP  │ Pico #   │
  ├────────────┼──────────┼──────────┤
  │ VCC        │ 3.3V     │ pin 36   │
  │ GND        │ GND      │ pin 38   │
  │ CS         │ GP17     │ pin 22   │
  │ RST        │ GP20     │ pin 26   │
  │ DC / RS    │ GP15     │ pin 20   │
  │ MOSI / SDI │ GP19     │ pin 25   │
  │ SCK        │ GP18     │ pin 24   │
  │ LED / BL   │ 3.3V     │ pin 36   │
  └────────────┴──────────┴──────────┘

  Buttons (internal pull-up, other leg to GND)
  ┌───────────────┬──────────┬──────────┐
  │ LISTEN        │ GP14     │ pin 19   │
  │ HOME          │ GP13     │ pin 17   │
  │ Shared GND    │ GND      │ pin 18   │
  └───────────────┴──────────┴──────────┘

  LEDs (anode → GP pin via 220Ω resistor, cathode → GND)
  ┌───────────────┬──────────┬──────────┐
  │ Red   LED     │ GP2      │ pin 4    │
  │ Green LED     │ GP3      │ pin 5    │
  │ Blue  LED     │ GP4      │ pin 6    │
  │ Shared GND    │ GND      │ pin 3    │
  └───────────────┴──────────┴──────────┘
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

import machine
import time
import network
import urequests
import ntptime
from modules.ili9341 import (
    ILI9341, color565,
    BLACK, ORANGE, ORANGE2, DARK_OR, WHITE, GREY, LGREY, D_GREY
)
from modules.temp_sensor import get_temp_reading

# ── CONFIG ────────────────────────────────────────────────────
SSID       = "Motorola"
PASSWORD   = "123456789"
SERVER_IP  = "10.21.142.150"
SERVER_URL = "http://" + SERVER_IP + ":5000"
TZ_OFFSET_S = 5 * 3600 + 30 * 60   # IST = UTC+5:30

# ── DISPLAY ───────────────────────────────────────────────────
spi = machine.SPI(
    0, baudrate=40_000_000, polarity=0, phase=0,
    sck=machine.Pin(18), mosi=machine.Pin(19),
)
tft = ILI9341(
    spi,
    cs=machine.Pin(17, machine.Pin.OUT),
    dc=machine.Pin(15, machine.Pin.OUT),
    rst=machine.Pin(20, machine.Pin.OUT),
    rotation=1,
)

# ── BUTTONS ───────────────────────────────────────────────────
btn_listen = machine.Pin(14, machine.Pin.IN, machine.Pin.PULL_UP)
btn_home   = machine.Pin(13, machine.Pin.IN, machine.Pin.PULL_UP)

# ── LEDs ──────────────────────────────────────────────────────
LED_PINS  = [2, 3, 4]
LED_NAMES = ["Red", "Green", "Blue"]
# Colour swatches for the on-screen LED indicators (RGB565)
LED_COLORS_ON  = [
    color565(220, 50,  50),   # red
    color565(50,  200, 80),   # green
    color565(60,  140, 255),  # blue
]
LED_COLORS_OFF = [
    color565(60,  20,  20),
    color565(20,  50,  20),
    color565(20,  30,  70),
]

leds = [machine.Pin(p, machine.Pin.OUT) for p in LED_PINS]
led_state = [False, False, False]   # local mirror of server state

def apply_leds(new_state):
    """Write new_state list [bool,bool,bool] to GPIO and update local mirror."""
    global led_state
    for i, val in enumerate(new_state):
        leds[i].value(1 if val else 0)
    led_state = list(new_state)

W, H = 320, 240

# ── STATES ────────────────────────────────────────────────────
STATE_HOME      = "home"
STATE_LISTEN    = "listening"
STATE_HAS_REPLY = "replied"
state      = STATE_HOME
last_reply = ""

# ── NTP ───────────────────────────────────────────────────────
ntp_synced = False
_NTP_HOSTS = ["time.cloudflare.com", "pool.ntp.org", "time.google.com"]

def sync_ntp(retries=5):
    global ntp_synced
    for attempt in range(retries):
        try:
            ntptime.host = _NTP_HOSTS[attempt % len(_NTP_HOSTS)]
            ntptime.settime()
            if machine.RTC().datetime()[0] > 2021:
                ntp_synced = True
                return
        except Exception:
            pass
        time.sleep(1)
    ntp_synced = False

def get_ist():
    rtc = machine.RTC().datetime()
    yr, mon, day, wd, hr, mn, sc = rtc[0],rtc[1],rtc[2],rtc[3],rtc[4],rtc[5],rtc[6]
    mn += 30; hr += 5
    if mn >= 60: mn -= 60; hr += 1
    if hr >= 24:
        hr -= 24; day += 1
        dim_list = [0,31,28,31,30,31,30,31,31,30,31,30,31]
        leap = (yr%4==0 and yr%100!=0) or (yr%400==0)
        dim  = dim_list[mon] + (1 if mon==2 and leap else 0)
        if day > dim:
            day=1; mon+=1
            if mon>12: mon=1; yr+=1
        wd = (wd+1)%7
    return hr, mn, sc, day, mon, yr, wd

DAYS   = ["Mon","Tue","Wed","Thu","Fri","Sat","Sun"]
MONTHS = ["","Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]

def fmt_time(h, m):
    ampm = "AM" if h < 12 else "PM"
    h12  = h % 12 or 12
    return "{:02d}:{:02d}".format(h12, m), ampm

def fmt_date(day, mon, yr, wd):
    return "{} {:02d} {} {}".format(DAYS[wd], day, MONTHS[mon], yr)

# ── TEMP ──────────────────────────────────────────────────────
def read_temp_str():
    try:
        return get_temp_reading()["deg_c"] + "C"
    except:
        return "---C"

# ── HEADER ────────────────────────────────────────────────────
def draw_header(title, temp_str=None):
    tft.fill_rect(0, 0, W, 32, ORANGE)
    tft.text("PIKA-AI", 8, 8, BLACK, ORANGE, scale=2)
    ts = temp_str if temp_str else read_temp_str()
    cx = (W - len(ts) * 12) // 2
    tft.text(ts, cx, 9, DARK_OR, ORANGE, scale=2)
    rx = W - len(title) * 6 - 6
    tft.text(title, rx, 13, BLACK, ORANGE, scale=1)
    tft.hline(0, 31, W, DARK_OR)

# ── HINT BAR ──────────────────────────────────────────────────
def draw_hint(text):
    tft.fill_rect(0, H - 18, W, 18, D_GREY)
    tft.hline(0, H - 19, W, ORANGE)
    cx = (W - len(text) * 6) // 2
    tft.text(text, cx, H - 14, GREY, D_GREY, scale=1)

# ── LED STRIP (shown on every screen) ─────────────────────────
# Three small circles in bottom-right of content area, above hint bar.
# They sit at y=205 so they clear the hint bar (y=222).
_LED_CX = [W - 70, W - 46, W - 22]   # x centres of the three dots
_LED_CY = 210
_LED_R  = 8

def draw_led_strip(state_list=None):
    """Draw the three LED indicator dots with current state colours."""
    s = state_list if state_list is not None else led_state
    for i in range(3):
        c = LED_COLORS_ON[i] if s[i] else LED_COLORS_OFF[i]
        tft.fill_circle(_LED_CX[i], _LED_CY, _LED_R, c)
        # White ring so off-state dots are still visible
        tft.circle(_LED_CX[i], _LED_CY, _LED_R, GREY)
    # Labels
    labels = ["R","G","B"]
    for i in range(3):
        tft.text(labels[i], _LED_CX[i]-3, _LED_CY+_LED_R+3, LGREY, BLACK, scale=1)

def refresh_led_strip():
    """Redraw LED dots in place (no full screen redraw)."""
    draw_led_strip()

# ── HOME SCREEN ───────────────────────────────────────────────
_prev_hm   = ""
_prev_ampm = ""
_prev_date = ""
_prev_temp = ""

def _draw_time_hm(text, color):
    cx = (W - len(text) * 24) // 2
    tft.text(text, cx, 70, color, BLACK, scale=4)

def _draw_ampm(text, color):
    cx = (W - len(text) * 18) // 2
    tft.text(text, cx, 138, color, BLACK, scale=3)

def _draw_date(text, color):
    cx = (W - len(text) * 12) // 2
    tft.text(text, cx, 38, color, BLACK, scale=2)

def _draw_temp_line(text, color):
    # Keep temp line away from LED dots (LED dots at x > 250)
    tft.text(text, 8, 175, color, BLACK, scale=2)

def _draw_ntp_label(color):
    label = "NTP synced" if ntp_synced else "No NTP sync"
    tft.text(label, 8, 200, color, BLACK, scale=1)

def draw_home_full():
    global _prev_hm, _prev_ampm, _prev_date, _prev_temp
    tft.fill(BLACK)
    ts = read_temp_str()
    draw_header("Home", ts)

    h, m, s, day, mon, yr, wd = get_ist()
    hm, ampm = fmt_time(h, m)
    date_str  = fmt_date(day, mon, yr, wd)
    temp_str  = "CPU " + ts

    tft.fill_rect(0, 33, 3, 24, ORANGE)
    tft.hline(20, 58,  W - 40, DARK_OR)
    tft.hline(20, 168, W - 40, DARK_OR)

    _draw_date(date_str, LGREY)
    _draw_time_hm(hm, ORANGE)
    _draw_ampm(ampm, ORANGE2)
    _draw_temp_line(temp_str, ORANGE2)
    _draw_ntp_label(GREY if ntp_synced else DARK_OR)
    draw_led_strip()
    draw_hint("HOME=stay  LISTEN=ask AI")

    _prev_hm   = hm
    _prev_ampm = ampm
    _prev_date = date_str
    _prev_temp = temp_str

def update_home_clock():
    global _prev_hm, _prev_ampm, _prev_date, _prev_temp
    ts = read_temp_str()
    h, m, s, day, mon, yr, wd = get_ist()
    hm, ampm = fmt_time(h, m)
    date_str  = fmt_date(day, mon, yr, wd)
    temp_str  = "CPU " + ts

    if hm != _prev_hm:
        _draw_time_hm(_prev_hm, BLACK)
        _draw_time_hm(hm, ORANGE)
        _prev_hm = hm
    if ampm != _prev_ampm:
        _draw_ampm(_prev_ampm, BLACK)
        _draw_ampm(ampm, ORANGE2)
        _prev_ampm = ampm
    if date_str != _prev_date:
        _draw_date(_prev_date, BLACK)
        _draw_date(date_str, LGREY)
        _prev_date = date_str
    if temp_str != _prev_temp:
        _draw_temp_line(_prev_temp, BLACK)
        _draw_temp_line(temp_str, ORANGE2)
        draw_header("Home", ts)
        _prev_temp = temp_str

# ── AI SCREENS ────────────────────────────────────────────────
def draw_response_area(text, scale=2):
    tft.fill_rect(0, 32, W, H - 51, BLACK)
    tft.fill_rect(0, 32, 3, H - 51, ORANGE)
    char_w   = 6 * scale
    line_h   = 9 * scale
    max_cols = (W - 16) // char_w
    words = text.split()
    lines, cur = [], ""
    for w in words:
        test = (cur + " " + w).strip()
        if len(test) <= max_cols:
            cur = test
        else:
            if cur: lines.append(cur)
            cur = w
    if cur: lines.append(cur)
    y = 40
    for line in lines:
        if y + line_h > H - 51: break
        tft.text(line, 10, y, WHITE, BLACK, scale=scale)
        y += line_h

def show_listening():
    tft.fill(BLACK)
    draw_header("Listening")
    tft.fill_rect(0, 32, 3, H - 51, ORANGE)
    tft.text_center("Listening...", 90, ORANGE, BLACK, scale=2)
    tft.text_center("Speak on the web page", 118, LGREY, BLACK, scale=1)
    draw_led_strip()
    draw_hint("LISTEN=cancel  HOME=home")

def show_reply(text):
    tft.fill(BLACK)
    draw_header("Reply")
    draw_response_area(text, scale=2)
    draw_led_strip()
    draw_hint("LISTEN=ask again  HOME=home")

def show_connecting(msg):
    tft.fill(BLACK)
    draw_header("...")
    tft.text_center(msg, 100, ORANGE, BLACK, scale=2)

# ── WIFI ──────────────────────────────────────────────────────
def connect_wifi():
    show_connecting("Joining WiFi...")
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    wlan.connect(SSID, PASSWORD)
    for i in range(20):
        if wlan.status() < 0 or wlan.status() >= 3: break
        show_connecting("Joining" + "." * (i % 4 + 1))
        time.sleep(1)
    if wlan.status() != 3:
        tft.fill(BLACK)
        draw_header("ERROR")
        tft.text_center("WiFi Failed!", 100, ORANGE, BLACK, scale=2)
        time.sleep(5)
        machine.reset()
    ip = wlan.ifconfig()[0]
    show_connecting("Connected!\n" + ip)
    time.sleep(2)   # settle before NTP UDP
    return ip

# ── SERVER CALLS ──────────────────────────────────────────────
def post_listening():
    try:
        r = urequests.post(SERVER_URL + "/listening"); r.close(); return True
    except: return False

def poll_reply():
    try:
        r = urequests.get(SERVER_URL + "/latest")
        d = r.json(); r.close()
        return d.get("reply", "")
    except: return None

def post_cleared():
    try:
        r = urequests.post(SERVER_URL + "/cleared"); r.close()
    except: pass

def fetch_led_state():
    """GET /led_state → [bool, bool, bool] or None on error."""
    try:
        r = urequests.get(SERVER_URL + "/led_state")
        d = r.json(); r.close()
        return [bool(d.get("led1")), bool(d.get("led2")), bool(d.get("led3"))]
    except: return None

# ── BUTTON HELPER ─────────────────────────────────────────────
def btn_read(pin):
    if pin.value() == 0:
        time.sleep_ms(30)
        if pin.value() == 0:
            while pin.value() == 0: time.sleep_ms(10)
            return True
    return False

# ── SPLASH ────────────────────────────────────────────────────
def show_splash():
    tft.fill(BLACK)
    tft.text_center("PIKA-AI", 55,  ORANGE, BLACK, scale=3)
    tft.text_center("AI Assistant", 96,  LGREY, BLACK, scale=2)
    tft.hline(20, 124, W - 40, ORANGE)
    tft.text_center("Groq + LLaMA 3.3", 136, GREY, BLACK, scale=1)
    tft.text_center("Kolkata, India  IST", 150, GREY, BLACK, scale=1)
    # Show LED demo on splash
    for i in range(3):
        tft.fill_circle(_LED_CX[i], 185, _LED_R, LED_COLORS_ON[i])
        tft.circle(_LED_CX[i], 185, _LED_R, WHITE)
    tft.text_center("LED IoT Demo", 200, LGREY, BLACK, scale=1)
    time.sleep(2)

# ── MAIN ──────────────────────────────────────────────────────
show_splash()
ip = connect_wifi()

for _attempt in range(5):
    show_connecting("Syncing NTP... {}/5".format(_attempt + 1))
    sync_ntp(retries=1)
    if ntp_synced: break
    time.sleep(1)

state            = STATE_HOME
last_reply       = ""
poll_count       = 0
ntp_resync_count = 0
led_poll_count   = 0   # poll LED state every ~2 s

draw_home_full()

while True:
    poll_count       += 1
    ntp_resync_count += 1
    led_poll_count   += 1

    # ── NTP hourly resync ─────────────────────────────────────
    if ntp_resync_count >= 18000:
        sync_ntp()
        ntp_resync_count = 0

    # ── Poll LED state from server every ~2 s ─────────────────
    if led_poll_count >= 10:
        led_poll_count = 0
        new_leds = fetch_led_state()
        if new_leds and new_leds != led_state:
            apply_leds(new_leds)
            refresh_led_strip()   # update dots on whatever screen is active

    pressed_listen = btn_read(btn_listen)
    pressed_home   = btn_read(btn_home)

    # ── HOME ──────────────────────────────────────────────────
    if state == STATE_HOME:
        if pressed_listen:
            state = STATE_LISTEN; last_reply = ""
            show_listening(); post_listening()
        else:
            if poll_count % 300 == 0:
                if poll_count % 9000 == 0: draw_home_full()
                else: update_home_clock()

    # ── LISTENING ─────────────────────────────────────────────
    elif state == STATE_LISTEN:
        if pressed_home:
            post_cleared(); state = STATE_HOME; last_reply = ""
            draw_home_full()
        elif pressed_listen:
            post_cleared(); state = STATE_HOME; last_reply = ""
            draw_home_full()
        else:
            reply = poll_reply()
            if reply and reply not in ("listening", "idle", last_reply):
                last_reply = reply
                state = STATE_HAS_REPLY
                show_reply(reply)

    # ── HAS REPLY ─────────────────────────────────────────────
    elif state == STATE_HAS_REPLY:
        if pressed_home:
            post_cleared(); state = STATE_HOME; last_reply = ""
            draw_home_full()
        elif pressed_listen:
            state = STATE_LISTEN; last_reply = ""
            show_listening(); post_listening()

    time.sleep_ms(200)