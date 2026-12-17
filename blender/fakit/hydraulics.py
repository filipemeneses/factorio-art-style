"""Local dimensions shared by the spillway builder and its placement check."""
import math

SURFACE = .19
RIM = .12


def reach(height):
    return .43 * math.sqrt(height)


def route(source, pool, width, offset=0, recess=.22, wake=0):
    """Place a south-facing lip over an earlier basin using world-space bounds."""
    lo, hi = source
    low, high = pool
    x = (lo[0] + hi[0]) / 2 + offset
    y = lo[1] - .19
    z = low[2] + SURFACE
    height = hi[2] - recess - z
    if height <= 0 or width <= 0 or recess < 0:
        raise ValueError("spillway needs a positive fall and width, with the lip below the roof")
    if abs(offset) + width / 2 + .07 > (hi[0]-lo[0])/2:
        raise ValueError("spillway lip extends past its supporting wall")
    # Allow for streamline jitter and moving froth on both sides of the impact.
    distance = reach(height)
    if not (low[0]+RIM <= x-width/2-.1 and x+width/2+.1 <= high[0]-RIM
            and low[1]+RIM <= y-1.09*distance-.16 and y-.91*distance+.16 <= high[1]-RIM):
        raise ValueError("spillway would miss the open water, move the basin or adjust the lip")
    if wake and y-distance-wake-.09 < low[1]+RIM:
        raise ValueError("cascade wake would cross the rim, extend the basin south")
    return {"at": [offset, y-(lo[1]+hi[1])/2], "z": z-hi[2], "height": height}
