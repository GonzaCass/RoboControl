from vozlab.sound_order import sound_order, ordered_pack
from vozlab.demo import DemoRemote, tone
from vozlab.packs import VoicePack, PackEntry


FIRST = ["开始清扫.wav", "开始回充.wav", "请清除主机周围障碍物.wav", "充电中.wav", "开始集尘.wav",
         "开机.wav", "关机.wav", "机器定位中.wav", "我在这里.wav"]


def test_common_events_lead_even_when_pack_labels_are_character_dialogue():
    snapshot = DemoRemote().read_library()
    pack = VoicePack("Mixed order", [PackEntry(n, s.data, "Z to A " + str(i))
                                   for i, (n, s) in enumerate(reversed(list(snapshot.sounds.items())))], [])
    ordered = ordered_pack(pack)
    assert [e.target for e in ordered.entries[:9]] == FIRST
    assert {e.target: e.data for e in ordered.entries} == {e.target: e.data for e in pack.entries}
    assert ordered.entries is not pack.entries


def test_native_z1300_filenames_use_same_event_priority():
    names = ["charging.wav", "welcome.wav", "auto_clean.wav", "recharge.wav", "am_here.wav", "unknown.wav"]
    assert sorted(names, key=sound_order) == ["auto_clean.wav", "recharge.wav", "charging.wav", "welcome.wav", "am_here.wav", "unknown.wav"]
