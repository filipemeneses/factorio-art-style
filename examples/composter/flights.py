from math import sin, cos, pi
from pathlib import Path
# OBJ uses Y up. Eight equal rows of seam plates and fasteners.
with Path(__file__).with_name("flights.obj").open("w") as f:
    for i in range(8):
        a = pi*i/4
        for z, length, width, r in [(0,2.44,.045,1.017)] + [(z,.082,.088,1.05) for z in (-1.1,-.64,-.31,.31,.64,1.1)]:
            for h in (.98,r):
                for x,y in [(-1,-1),(1,-1),(1,1),(-1,1)]:
                    t = x*width/2
                    print(f"v {h*cos(a)-t*sin(a):.6f} {h*sin(a)+t*cos(a):.6f} {z+y*length/2:.6f}", file=f)
            for face in ("1234","8765","1562","2673","3784","4851"):
                print("f",*(int(n)-9 for n in face),file=f)
