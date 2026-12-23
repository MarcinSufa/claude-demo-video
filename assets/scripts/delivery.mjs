// delivery.mjs: encode settings of the files the user receives, the Node twin of delivery.py.

const CLIP = {
  small: ['-crf', '26', '-tune', 'stillimage'],
  high: ['-crf', '18'],
};
// The frame around the film is a still picture, so a higher CRF holds (SSIM 0.997 at 28).
const FRAMED = {
  small: { video: ['-crf', '28'], audio: '96k' },
  high: { video: ['-crf', '18'], audio: '192k' },
};

const x264 = (rate) => ['-c:v', 'libx264', '-preset', 'slow', ...rate, '-pix_fmt', 'yuv420p'];

function pick(table, quality) {
  if (!Object.hasOwn(table, quality)) {
    throw new Error(`quality must be one of ${Object.keys(table).join(', ')}, got ${JSON.stringify(quality)}`);
  }
  return table[quality];
}

export const videoArgs = (quality) => x264(pick(CLIP, quality));

export function framedArgs(quality) {
  const { video, audio } = pick(FRAMED, quality);
  return [...x264(video), '-c:a', 'aac', '-b:a', audio];
}
