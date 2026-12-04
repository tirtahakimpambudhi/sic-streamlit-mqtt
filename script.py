# pip install paho-mqtt
import time
import paho.mqtt.client as mqtt

TOPIK_FOTO = "parkir/foto"
TOPIK_HASIL = "parkir/hasil"
TOPIK_ALARM = "parkir/alarm"


def on_connect(client, userdata, flags, rc, properties=None):
    if rc == 0:
        print("Terhubung ke broker MQTT.")
        client.subscribe([
            (TOPIK_FOTO, 0),
            (TOPIK_HASIL, 0),
            (TOPIK_ALARM, 0),
        ])
        print(f"Subscribe ke: {TOPIK_FOTO}, {TOPIK_HASIL}, {TOPIK_ALARM}")
    else:
        print("Gagal terhubung, kode rc:", rc)


def on_message(client, userdata, msg):
    teks = msg.payload.decode("utf-8", errors="ignore")

    if msg.topic == TOPIK_FOTO:
        nama = f"parkir_{int(time.time())}.jpg"
        with open(nama, "wb") as f:
            f.write(msg.payload)
        print(f"[{TOPIK_FOTO}] Tersimpan: {nama} ({len(msg.payload)} byte)")

    elif msg.topic == TOPIK_HASIL:
        print(f"[{TOPIK_HASIL}] Hasil klasifikasi: {teks}")

    elif msg.topic == TOPIK_ALARM:
        print(f"[{TOPIK_ALARM}] Status alarm: {teks}")


# Untuk paho-mqtt 2.x gunakan CallbackAPIVersion.VERSION2 (atau VERSION1)
client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
client.username_pw_set("ajbkvbp/device", "kDrjvEmhsEyKvvJs")
client.on_connect = on_connect
client.on_message = on_message

client.connect("public.runmqtt.com", 1883, keepalive=60)
client.loop_forever()