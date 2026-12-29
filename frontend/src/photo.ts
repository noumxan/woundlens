const PIXELS = 24_900_000 // the server refuses photos over 25 megapixels
const LIMIT = 3_800_000 // hosted functions refuse bodies over about 4.5 MB

/** The day the camera says the photo was taken. The earliest date in the EXIF block is the original. */
export async function cameraDate(b: Blob): Promise<string | null> {
  const head = new TextDecoder('latin1').decode(await b.slice(0, 131072).arrayBuffer())
  const at = head.indexOf('Exif\0\0')
  if (at < 0) return null
  const dates = [...head.slice(at).matchAll(/((?:19|20)\d\d):(0[1-9]|1[0-2]):(0[1-9]|[12]\d|3[01]) \d\d:\d\d:\d\d/g)]
  return dates.map((m) => `${m[1]}-${m[2]}-${m[3]}`).sort()[0] ?? null
}

/** Shrinks only photos too big to send. The camera date is read first, because shrinking removes it. */
export async function readyToSend(b: Blob): Promise<{ photo: Blob; date: string | null }> {
  const date = await cameraDate(b)
  const img = await createImageBitmap(b)
  if (b.size <= LIMIT && img.width * img.height <= PIXELS) return { photo: b, date }
  for (const side of [3200, 2400, 1800]) {
    const k = Math.min(1, side / Math.max(img.width, img.height))
    const c = document.createElement('canvas')
    c.width = Math.round(img.width * k)
    c.height = Math.round(img.height * k)
    const g = c.getContext('2d')!
    g.imageSmoothingQuality = 'high'
    g.drawImage(img, 0, 0, c.width, c.height)
    const photo = await new Promise<Blob | null>((r) => c.toBlob(r, 'image/jpeg', 0.92))
    if (photo && photo.size <= LIMIT) return { photo, date }
  }
  throw new Error('This photo is too large to send. Take it again at a lower resolution.')
}
