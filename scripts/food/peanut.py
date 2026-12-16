"""Falling peanut crumbs for the aligned V9 mochi plate only."""

import math
import numpy as np
from scipy.ndimage import map_coordinates


def sat(v):
    return np.clip(v, 0., 1.)


def smooth(t):
    t = sat(t)
    return t*t*(3.-2.*t)


STENCILS = {k: np.meshgrid(np.arange(-k, k+1, dtype='f'), np.arange(-k, k+1, dtype='f'))
            for k in range(1, 18)}


def stamp(img, x, y, r0, vx, vy, alpha, color, sharp, shadow):
    """Subpixel crumb with shutter length, depth of field and contact shadow."""
    if alpha < .018:
        return
    k = int(min(17, math.ceil(3*sharp+max(abs(vx), abs(vy))*.52+1.35*r0)))
    a, b = int(x)-k, int(y)-k
    size = 2*k+1
    if a < 0 or b < 0 or b+size+2 > img.shape[0] or a+size+1 > img.shape[1]:
        return
    u, v = STENCILS[k]
    u, v = u+(a+k-x), v+(b+k-y)
    frac = np.clip((u*vx+v*vy)/max(.0001, vx*vx+vy*vy), -.5, .5)
    dx, dy = u-frac*vx, v-frac*vy
    radius = np.sqrt((dx*1.03)**2+(.92*dy+.11*dx)**2)
    kernel = np.exp(-.5*((np.maximum(0, radius-.59*r0))/sharp)**2)
    patch = img[b:b+size, a:a+size]
    if shadow > 0:
        edge = img[b+2:b+size+2, a+1:a+size+1]
        edge *= 1.-(shadow*kernel)[:, :, None]
    light = (1.-np.clip((.064*dx+.104*dy)/max(1., r0), -.19, .17))[:, :, None]
    patch += (np.minimum(255., color*light)-patch)*(alpha*kernel)[:, :, None]


def dust(model):
    """Release one pinch near the middle of the shot, then anchor to the mesh."""
    rng = np.random.default_rng(36)
    packet = 167
    groups = np.repeat(np.arange(packet), rng.integers(3, 10, packet))
    count = len(groups)

    def bunch(sd=1.):
        return rng.normal(0, sd, packet)[groups]

    def g(sd=1.):
        return rng.normal(0, sd, count)

    # Loose clusters with a range of falling speeds and depths.
    lag = bunch(.166)+g(.028)
    landing = .372+lag
    r = np.clip(rng.lognormal(.245, .52, count), .44, 4.)
    sx = np.clip(1020-255*lag+bunch(84)+g(19), 737, 1215)
    sy = 635.+287.*(1.-np.sqrt(1.-((sx-965.)/312.)**2))+abs(45.+bunch(32)+g(9))
    uv = np.array([(sy-332.)*.25, (sx+12.)*.25])
    xp, zp = [map_coordinates(model.verts[:, :, c], uv, order=1, mode='nearest') for c in (0, 2)]

    def world(time):
        # time=0 is six frames before the centre, even on a longer preview.
        angle = (time-.2)*model.rate
        ca, sa = np.cos(angle), np.sin(angle)
        x = 960+model.scale*(model.cx-960+xp*ca+zp*sa)
        y = 515+model.scale*(sy-515+model.s*(zp*(1-ca)+xp*sa))
        return x, y

    xt, yt = world(landing)
    gravity = np.clip(1210+bunch(135)+g(67), 740, 1540)
    vy = np.clip(1570+bunch(114)+g(53)+65*(r-1.25), 1230, 2030)
    vx = np.clip(-856+1.65*(sx-1000)+bunch(54)+g(56), -1350, -335)
    airmass = bunch(1)+g(.17)
    bounce = (r > 1.9)*(rng.random(count) < .50)
    flight = bounce*rng.uniform(.042, .097, count)
    slide = np.sign(sx-955)*rng.uniform(3., 31., count)*bounce+g(1.)
    tint = rng.uniform(0, 1, count)
    color = np.clip(np.array([70., 151., 218.])+np.array([72., 66., 44.])*tint[:, None]
                    +g(12)[:, None], 20, 255)
    color[rng.uniform(size=count) < .065] *= .85

    def render(frame, i):
        t = (i-(model.n-13)*.5)/30.
        d = t-landing
        up, down = np.minimum(0, d), np.maximum(d, 0.)
        xh, yh = world(t)
        f = sat(down/(flight+.00001))
        rebound = flight*370*f*(1.-f)
        runout = slide*(1.-np.exp(-down*17))
        x = np.where(d < 0, xt+vx*up+430.*up**2, xh+runout)
        y = np.where(d < 0, yt+vy*up+.5*gravity*up**2, yh-rebound+np.abs(runout)*.74)
        focus = .50+np.abs(airmass)*.54+np.maximum(0, -up-.11)*1.92
        focus = np.where(d >= 0, .43+np.abs(airmass)*.10, focus)
        weight = r*r/(r*r+focus**2)
        velx = np.where(d < 0, (vx+860.*up)/328., .24)
        vely = np.where(d < 0, (vy+gravity*up)/328., 0.)
        alpha = np.where(d < 0, .95*weight*(1.-.39*sat(-up*2.)), .86*weight)
        alpha *= 1.-.966*smooth((1350.-x)/112.)*smooth((550.-y)/117.)
        strength = np.where(d >= 0, .17*weight*sat(1.-rebound/6.), .0)
        idx = np.flatnonzero((y > 1) & (y < 1068) & (alpha > .04) & (up > -.8))
        img = frame.astype('f')
        for j in idx:
            stamp(img, x[j], y[j], r[j], velx[j], vely[j], alpha[j], color[j],
                  focus[j], strength[j])
        return np.uint8(np.clip(img+.5, 0, 255))

    return render
