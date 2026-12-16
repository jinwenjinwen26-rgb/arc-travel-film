#!/usr/bin/env python3
"""Render a short, silent, fixed-camera V9 food insert from an aligned frame."""

import argparse
import ctypes as ct
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import cv2 as cv
import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.optimize import least_squares


W, H = 1920, 1080
X = np.arange(W, dtype='f')[None, :]
Y = np.arange(H, dtype='f')[:, None]

# Bowl depth, wall taper and visible raised surfaces (x, y, rx, ry, height, radians).
# These presets are calibrated to V9 plates. For new arrangements use --crown.
BOWLS = {
    'bowl': (145, 0.12, []),
    'rice': (202, 0.13, [
        (911, 1014, 828, 392, 115, 0.0),
    ]),
    'soup': (215, 0.19, [
        (341, 1040, 302, 163, 102, -0.23),
        (1272, 977, 254, 171, 106, -0.29),
        (772, 1003, 117, 70, 22, 0),
    ]),
    'shrimp': (145, 0.12, [
        (186, 946, 279, 185, 126, -0.12),
        (980, 844, 419, 301, 178, -0.08),
        (1607, 919, 292, 201, 124, 0.16),
        (1287, 1020, 157, 75, 56, 0.07),
    ]),
    'yuli': (131, 0.13, [
        (896, 888, 449, 241, 103, -0.13),
        (1149, 784, 314, 196, 89, 0.18),
        (527, 939, 223, 193, 76, 0.27),
    ]),
    'clam': (142, 0.17, [
        (202, 964, 183, 118, 67, -0.08),
        (593, 971, 158, 103, 81, -0.12),
        (889, 867, 181, 163, 104, 0.12),
        (1131, 792, 126, 135, 72, 0.31),
        (1340, 736, 179, 117, 71, 0.49),
        (1309, 1022, 146, 112, 58, -0.38),
    ]),
    'chili': (176, 0.18, [
        (526, 826, 240, 63, 30, -0.35),
        (830, 900, 366, 96, 35, -0.23),
        (494, 1002, 256, 85, 40, -0.3),
        (1263, 917, 323, 74, 36, -0.4),
        (1054, 796, 255, 60, 22, -0.28),
    ]),
    'egg': (15, 0, [
        (931, 1059, 432, 312, 119, 0.0),
        (583, 781, 419, 103, 34, -0.37),
        (1424, 811, 318, 102, 54, 0.45),
    ]),
    'basket': (284, 0.045, [
        (378, 961, 303, 208, 173, -0.09),
        (924, 876, 289, 203, 155, 0.11),
        (1402, 950, 275, 224, 155, -0.29),
        (900, 1103, 427, 229, 146, 0.05),
    ]),
    'juice': (142, 0.072, [
        (412, 903, 193, 83, 23, -0.1),
        (900, 816, 185, 88, 26, 0.4),
        (1198, 915, 192, 84, 28, 0.19),
    ]),
    'mochi': (199, 0.085, [
        (967, 831, 328, 238, 144, 0.0),
        (395, 756, 245, 167, 93, 0.0),
        (1528, 778, 263, 185, 101, 0.05),
        (261, 1082, 305, 203, 114, 0),
        (1610, 1090, 305, 222, 126, 0),
    ]),
}
DOMES = ('dome', 'pastry', 'ice')


def smooth(t):
    t = np.clip(t, 0., 1.)
    return t*t*(3. - 2.*t)


def remap(image, x, y):
    x, y = np.broadcast_arrays(x, y)
    return cv.remap(image, x.astype('f', copy=False), y.astype('f', copy=False),
                    cv.INTER_CUBIC, borderMode=cv.BORDER_REFLECT_101)


def blend(a, b, alpha):
    return cv.blendLinear(a, b, 1. - alpha, alpha)


def stack(*arrays):
    return np.ascontiguousarray(np.stack(np.broadcast_arrays(*arrays), -1), 'f')


def texture(opt):
    image = cv.imread(str(opt.image))
    if image is None:
        raise ValueError(f'无法读取底图 {opt.image}')
    if opt.v9_align:
        if image.shape[:2] != (941, 1672) or opt.preset != 'mochi':
            raise ValueError('--v9-align 限 V9 的 1672 × 941 麻糬底图')
        image = remap(image, (X+.5)*image.shape[1]/W-.5,
                      (Y-67.+.5-42.*((X-960.)/960.)**2)*image.shape[0]/H-.5)
    elif image.shape[:2] != (H, W):
        raise ValueError('请先把无字底图构图对齐到 1920 × 1080')

    if opt.mask:
        a = cv.imread(str(opt.mask), cv.IMREAD_GRAYSCALE)
        if a is None or a.shape != (H, W):
            raise ValueError('请提供与画面对齐的 1920 × 1080 黑白遮罩')
        alpha = a.astype('f')/255.
    elif opt.preset == 'mochi':
        # For light ceramic on a dark table only. Prefer a mask if highlights intrude.
        bright = cv.cvtColor(image, cv.COLOR_BGR2GRAY)[476:725] > 152
        if not np.all(np.any(bright, axis=0)):
            raise ValueError('找不到完整白瓷盘边缘，请提供 --mask')
        rim = gaussian_filter1d((np.argmax(bright, axis=0)+476.).astype('f'), 4)
        alpha = smooth((Y-rim[None, :]+3.5)/7.)
    else:
        raise ValueError('请用 --mask 指定黑底白前景的盘缘遮罩')
    if alpha[:412].max() > .01 or alpha[-1].min() < .99 or np.min(np.diff(alpha, axis=0)) < -.01:
        raise ValueError('遮罩每栏须由上方黑色背景过渡至下方白色前景，不能有镂空')
    return image, alpha


def fit_rim(alpha):
    line = H-alpha.sum(axis=0)
    x = X[0].astype('d')

    def residual(params):
        radius, elevation, cx, top = params
        expected = top+elevation*(radius-np.sqrt(np.maximum(1, radius**2-(x-cx)**2)))
        return np.r_[expected-line, 1.2*(radius-1410.), .45*(cx-960.)]

    fit = least_squares(residual, [1400, .56, 960., 516.],
                        bounds=([1150, .32, 850., 458.], [1900, .88, 1090., 590.]),
                        loss='soft_l1', f_scale=6.)
    if abs(fit.x[-1]-515.) > 35 or np.percentile(abs(fit.fun[:-2]), 95) > 30:
        raise ValueError('圆弧偏离 V9 构图，请检查底图与遮罩的弧顶及两侧')
    print(f'弧顶估计 ({fit.x[2]:.1f}, {fit.x[-1]:.1f})，左右边界高度 {line[0]:.1f}、{line[-1]:.1f}')
    return fit.x, line


def compile_projector(folder):
    compiler = os.getenv('CXX') or shutil.which('clang++') or shutil.which('g++')
    if not compiler:
        raise ValueError('找不到 C++17 编译器，请设定 CXX 或使用 clang++、g++')
    mac = sys.platform == 'darwin'
    source = Path(__file__).resolve().with_name('platter.cpp')
    lib = Path(folder)/('platter.dylib' if mac else 'platter.so')
    subprocess.run([compiler, '-std=c++17', '-O3', '-fPIC',
                    '-dynamiclib' if mac else '-shared', str(source), '-o', str(lib)], check=True)
    projector = ct.CDLL(str(lib.resolve())).draw
    projector.argtypes = [ct.c_void_p, ct.c_int, ct.c_int] + [ct.c_float]*5 + [ct.c_void_p]*3
    projector.restype = None
    return projector


def bowl_depth(opt, u, v, radius, cx, sz, delta):
    drop, slope, crowns = BOWLS[opt.preset]
    if opt.well:
        drop, slope = opt.well
    if opt.crown:
        crowns = [(*p[:5], math.radians(p[5])) for p in opt.crown]
    rim = np.sqrt(np.maximum(radius*radius-(u-cx)**2, 1))
    wall = radius-slope*np.maximum(sz*rim-delta-14, 0.)
    body = np.sqrt(np.maximum(1., wall*wall-(u-cx)**2))
    raised = np.zeros_like(body)
    for x0, y0, rx, ry, height, angle in crowns:
        dx, dy = u-x0, v-y0
        ca, sa = math.cos(angle), math.sin(angle)
        distance = ((dx*ca+dy*sa)/rx)**2 + ((dy*ca-dx*sa)/ry)**2
        raised = np.maximum(raised, np.exp(-1.015*distance)*height)
    face = (delta+drop)/sz-raised*np.sqrt(1.-sz*sz)/sz
    return .5*(body+face-np.sqrt((body-face)**2+16.**2))


class Turntable:
    def __init__(self, opt, projector):
        self.draw = projector
        self.n = opt.frames
        self.scale = 1.062 if self.n <= 28 else 1.095
        image, alpha = texture(opt)
        (radius, sz, self.cx, top), line = fit_rim(alpha)
        self.y0 = top+radius*sz
        u = np.arange(-12, 1936, 4, dtype='f')[None, :]
        v = np.arange(332, 1150, 4, dtype='f')[:, None]
        q = u-self.cx
        delta = self.y0-v

        if opt.preset in DOMES:
            # Near face of a spheroid has opposite depth to a distant bowl rim.
            self.rate = -math.radians(opt.speed if opt.speed is not None else 5.95)
            s = .066 if opt.preset == 'ice' else .102
            radial = radius*sz
            polar = np.sqrt((radial**2-radius**2*s*s)/(1.-s*s))
            rad = 1.-(q/radius)**2-(delta/radial)**2
            raw = np.sqrt(np.maximum(0., .5*(rad+np.sqrt(rad*rad+.038**2))))
            z = delta*s/(sz*sz)-(radius*polar*np.sqrt(1.-s*s)/radial)*raw
            if opt.preset == 'pastry':
                z += 92*smooth((v-840)/218)*np.exp(-((q-50)/470)**2)
        else:
            self.rate = math.radians(opt.speed if opt.speed is not None else 5.55)
            s = sz
            z = bowl_depth(opt, u, v, radius, self.cx, s, delta)
        self.s = s
        self.elev = math.asin(s)
        altitude = (delta-s*z)/np.sqrt(1.-s*s)
        xyz = stack(q, altitude, z)
        dy, dx = np.gradient(xyz, axis=(0, 1))
        normals = np.cross(dx, dy)
        normals /= np.maximum(np.linalg.norm(normals, axis=-1, keepdims=True), 1e-9)
        self.verts = np.ascontiguousarray(np.concatenate([xyz, stack(u, v), normals], axis=2), 'f')

        # Static background behind the rim. Only the projected foreground moves.
        offset = Y-gaussian_filter1d(line, 2)[None, :]
        clean = remap(image, X, np.where(offset > -10, line-12-.43*(offset+10), Y))
        bg = blend(image, cv.GaussianBlur(clean, (13, 13), 3.2), smooth((offset+17.)/8.))
        self.bg = remap(bg, 960+(X-960)/self.scale, 515+(Y-515)/self.scale)
        fg = remap(image, X, np.maximum(Y, line+1.55))
        edgefill = blend(image, fg, .61*smooth((4.4-offset)/7.))
        self.material = cv.merge([*cv.split(edgefill), np.uint8(alpha*255)])

    def sample(self, frame):
        angle = (frame-.5*(self.n-1))*self.rate/30.
        u, v, light = [np.empty((H-412, W), 'f') for _ in range(3)]
        u.fill(-1e5)
        self.draw(self.verts.ctypes.data, *self.verts.shape[:2], angle, self.elev,
                  self.scale, self.cx, self.y0, u.ctypes.data, v.ctypes.data, light.ctypes.data)
        if u.min() < -5000:
            raise ValueError('旋转超出底图可见范围，请缩短镜头或降低 --speed')
        plane = remap(self.material, u, v)
        lit = plane[:, :, :3].astype('f')*light[:, :, None]
        alpha = plane[:, :, 3:4].astype('f')/255.
        bg = self.bg[412:].astype('f')
        return bg+alpha*(lit-bg)

    def frame(self, i):
        result = self.bg.copy()
        # Integrate the projected plate over a short shutter interval.
        half = .5*(self.sample(i-.14)+self.sample(i+.14))
        result[412:] = np.uint8(np.clip(half+.5, 0, 255))
        return result


def encode(opt, folder, model):
    ffmpeg = opt.ffmpeg or os.getenv('FFMPEG') or shutil.which('ffmpeg')
    if not ffmpeg:
        try:
            from imageio_ffmpeg import get_ffmpeg_exe
            ffmpeg = get_ffmpeg_exe()
        except ImportError:
            raise ValueError('找不到 FFmpeg，请用 --ffmpeg 指定执行档') from None
    temporary = Path(folder)/'insert.mp4'
    effect = None
    if opt.dust:
        from peanut import dust
        effect = dust(model)
    args = [ffmpeg, '-v', 'error', '-f', 'rawvideo', '-s', '1920x1080',
            '-pix_fmt', 'bgr24', '-r', '30', '-i', '-', '-vf',
            'scale=out_color_matrix=bt709:out_range=tv', '-c:v', 'libx264', '-crf', '13',
            '-preset', 'fast', '-pix_fmt', 'yuv420p', '-colorspace', 'bt709',
            '-color_primaries', 'bt709', '-color_trc', 'bt709', '-an',
            '-movflags', '+faststart', str(temporary)]
    with subprocess.Popen(args, stdin=subprocess.PIPE) as encoder:
        for i in range(model.n):
            frame = model.frame(i)
            if effect:
                frame = effect(frame, i)
            encoder.stdin.write(frame.tobytes())
    if encoder.returncode:
        raise ValueError(f'FFmpeg 输出失败，代码 {encoder.returncode}')
    os.link(temporary, opt.output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--mask', type=Path, help='1920 × 1080，背景黑、盘缘往下白')
    parser.add_argument('--frames', type=int, default=13)
    parser.add_argument('--preset', choices=(*BOWLS, *DOMES), default='bowl')
    parser.add_argument('--speed', type=float, help='每秒旋转度数，负值反向')
    parser.add_argument('--well', nargs=2, type=float, metavar=('DEPTH', 'TAPER'))
    parser.add_argument('--crown', nargs=6, type=float, action='append',
                        metavar=('X', 'Y', 'RX', 'RY', 'HEIGHT', 'DEG'))
    parser.add_argument('--dust', action='store_true', help='V9 中央麻糬撒粉')
    parser.add_argument('--v9-align', action='store_true', help='仅校正 V9 原始整盘麻糬底图')
    parser.add_argument('--ffmpeg', help='FFmpeg 执行档位置')
    opt = parser.parse_args()
    if opt.output.suffix.lower() != '.mp4' or opt.output.exists():
        parser.error('请指定尚未使用的 .mp4 输出档名')
    if opt.frames < 2 or (opt.speed is not None and
                          (not math.isfinite(opt.speed) or not 0 < abs(opt.speed) <= 30)):
        parser.error('请至少输出两格，转速绝对值需介于 0 至 30 度之间')
    if opt.dust and opt.preset != 'mochi':
        parser.error('撒粉落点限 --preset mochi')
    if opt.preset in DOMES and (opt.well or opt.crown):
        parser.error('球面预设没有盘深与配料起伏参数')
    if opt.well and not (0 <= opt.well[0] <= H and 0 <= opt.well[1] <= 1):
        parser.error('--well 深度须在 0–1080，锥度须在 0–1')
    for p in opt.crown or []:
        if not all(math.isfinite(x) and abs(x) < 5000 for x in p) or min(p[2:5]) <= 0:
            parser.error('请检查 --crown 的数值，半径与高度须大于零')
    cv.setNumThreads(3)
    try:
        opt.output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='arc-food-', dir=opt.output.parent) as folder:
            model = Turntable(opt, compile_projector(folder))
            encode(opt, folder, model)
    except (OSError, ValueError, subprocess.CalledProcessError) as err:
        parser.error(str(err))
    print(f'{opt.output}，{model.n} 格，1920 × 1080，30 fps，无声')


if __name__ == '__main__':
    main()
