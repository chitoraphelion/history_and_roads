"""Самый благоприятный угол пределов проверки: все величины одновременно на «быстрой» границе (шаги А, Б, В)."""
import json
import kvo

if __name__ == "__main__":
    p = dict(kvo.BASE, speed=325.0, ech=0.8, cap=1.3, cap_east=1.3, kvo_shift=-1, oth_shift=-1, unload=2.0, bg=False)
    lad = kvo.ladder(p)
    lad.pop("_lots"); lots = lad.pop("_lotlast")
    out = dict(p=p, res=kvo.slim(lad), lots=lots)
    print(json.dumps(out["res"], ensure_ascii=False))
    kvo.save("corner", out)
