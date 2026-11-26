"""Regenerate the README figures from the checked-in activity evaluation.

Run with Python, Matplotlib, and Pillow installed.
"""

import json
from pathlib import Path

import matplotlib

matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.ticker import PercentFormatter
from PIL import Image, ImageDraw, ImageFont


DOCS = Path(__file__).resolve().parent
SOURCE = DOCS.parent / 'Software/STEM_Final_Project/public_models/activity_evaluation.json'
OUT = DOCS / 'media'
BG, PANEL, TEXT, MUTED = '#101b29', '#192b3e', '#f2f8ff', '#b6ccdd'
TEAL, BLUE, VIOLET, AMBER = '#59dfc7', '#8fbeff', '#c3aaff', '#ffd286'


def plot_style():
    plt.rcParams.update({
        'figure.facecolor': BG, 'axes.facecolor': BG, 'text.color': TEXT,
        'axes.labelcolor': TEXT, 'xtick.color': MUTED, 'ytick.color': MUTED,
        'axes.spines.top': False, 'axes.spines.right': False,
        'axes.spines.bottom': False, 'axes.spines.left': False,
        'font.family': 'DejaVu Sans', 'font.size': 12,
        'grid.color': '#32475d',
    })


def chart_scores(report):
    fig, ax = plt.subplots(figsize=(9.2, 3.55), layout='constrained')
    fig.suptitle('Activity classifier · held-out results', fontsize=21, fontweight='bold')
    labels = ['Accuracy', 'Balanced accuracy', 'Majority-class baseline']
    keys = ['accuracy', 'balanced_accuracy', 'majority_class_baseline']
    scores = [100 * report[key] for key in keys]
    bars = ax.barh(labels, scores, color=[TEAL, BLUE, AMBER], height=.55, zorder=2)
    ax.bar_label(bars, labels=[f'{value:.2f}%' for value in scores], padding=7, color=TEXT)
    ax.invert_yaxis()
    ax.set(xticks=range(0, 101, 20), xlim=(0, 106), xlabel=f"{report['test_windows']:,} labeled windows from participants held out of training")
    ax.xaxis.set_major_formatter(PercentFormatter(xmax=100, decimals=0))
    ax.grid(axis='x', zorder=0)
    ax.tick_params(length=0)
    fig.savefig(OUT / 'activity-evaluation.png', dpi=140, bbox_inches='tight', pad_inches=.23)
    plt.close(fig)


def chart_confusion(report):
    fig, ax = plt.subplots(figsize=(7.35, 5.25), layout='constrained')
    fig.suptitle('Activity classifier · confusion matrix', fontsize=20, fontweight='bold')
    labels = [name.title() for name in report['classes']]
    counts = report['confusion_matrix']
    shares = [[count / sum(row) for count in row] for row in counts]
    plot = ax.imshow(shares, cmap='PuBuGn', vmin=0, vmax=1)
    ax.set(xticks=range(len(labels)), yticks=range(len(labels)), xticklabels=labels, yticklabels=labels,
           xlabel='Predicted class', ylabel='Actual class')
    ax.tick_params(length=0, pad=9)
    for y, row in enumerate(counts):
        for x, count in enumerate(row):
            share = shares[y][x]
            color = 'white' if share >= .7 else '#142539'
            ax.text(x, y - .09, f'{count:,}', ha='center', va='center', fontweight='bold', color=color)
            ax.text(x, y + .15, f'{share:.1%}', ha='center', va='center', fontsize=10, color=color)
    scale = fig.colorbar(plot, ax=ax, shrink=.88, format=PercentFormatter(xmax=1, decimals=0))
    scale.set_label('Share of actual class')
    fig.savefig(OUT / 'activity-confusion-matrix.png', dpi=140, bbox_inches='tight', pad_inches=.23)
    plt.close(fig)


def animation():
    phases = [
        ('Sample motion', 'The MPU6050 measures acceleration and rotation.', 'About 4 seconds of movement → 200 resampled points', TEAL),
        ('Extract features', 'The Pi summarizes each motion window.', 'Acceleration, angular motion, jerk, cadence, periodicity', BLUE),
        ('Score four classes', 'The forest averages scores from 60 decision trees.', 'Stationary · Walking · Running · Other', VIOLET),
        ('Report activity', 'The runtime accepts a class score of 80% or higher.', 'Lower score → Uncertain', AMBER),
    ]
    regular = font_manager.findfont('DejaVu Sans')
    bold = font_manager.findfont(font_manager.FontProperties(family='DejaVu Sans', weight='bold'))

    def font(size, heavy=False):
        return ImageFont.truetype(bold if heavy else regular, size)

    def draw_frame(active):
        title, subtitle, detail, color = phases[active]
        canvas = Image.new('RGB', (960, 342), BG)
        draw = ImageDraw.Draw(canvas)
        draw.text((34, 24), 'SMARTTRACK / ON-DEVICE ACTIVITY INFERENCE', font=font(19, True), fill=TEAL)
        draw.rounded_rectangle((30, 62, 930, 247), 19, fill=PANEL)
        draw.text((54, 86), title, font=font(40, True), fill=color)
        draw.text((56, 151), subtitle, font=font(25), fill=TEXT)
        draw.text((56, 197), detail, font=font(22), fill=MUTED)
        for index, (label, _, _, tint) in enumerate(phases):
            x = 30 + index * 229
            draw.rounded_rectangle((x, 268, x + 211, 316), 10, fill=tint if index == active else PANEL)
            draw.text((x + 105, 292), label, font=font(17, True), fill=BG if index == active else MUTED, anchor='mm')
        return canvas

    frames = [draw_frame(index) for index in range(len(phases))]
    frames[0].save(OUT / 'activity-inference.gif', save_all=True, append_images=frames[1:], duration=[1200] * len(frames), optimize=True)


def main():
    report = json.loads(SOURCE.read_text(encoding='utf-8'))
    plot_style()
    chart_scores(report)
    chart_confusion(report)
    animation()


if __name__ == '__main__':
    main()
