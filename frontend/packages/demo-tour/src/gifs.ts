// The GIFs of the two demos (ADR-0058): four moving cats per child, drawn here, because Giphy's own pictures may not be
// republished. « Connecting to Giphy » and « downloading » only change what this browser tab remembers.
import { GIFS, read, write, type Lang } from './shared'

export type DemoGifs = { connected: boolean; pending: number[]; approved: number[] }
export const demoGifs = (): DemoGifs => read<DemoGifs>(GIFS) ?? { connected: false, pending: [], approved: [] }
export const setDemoGifs = (gifs: DemoGifs) => write(GIFS, gifs)

type Cat = { emoji: string; from: string; to: string; move: string; around: string; title: Record<Lang, string> }
const CATS: Cat[] = [
  { emoji: '😺', from: '#f9a8d4', to: '#8b5cf6', move: '0%{transform:rotate(-16deg)}50%{transform:translateY(-22px) rotate(16deg)}100%{transform:rotate(-16deg)}', around: '🎉',
    title: { fr: 'Chat qui danse', en: 'Dancing cat', de: 'Tanzende Katze', nl: 'Dansende kat' } },
  { emoji: '🙀', from: '#1f2937', to: '#7f1d1d', move: '0%{transform:translateX(-5px) scale(1.1)}50%{transform:translateX(5px) scale(1.25)}100%{transform:translateX(-5px) scale(1.1)}', around: '👻',
    title: { fr: 'Chat qui a peur', en: 'Scared cat', de: 'Erschrockene Katze', nl: 'Bange kat' } },
  { emoji: '😻', from: '#fda4af', to: '#f43f5e', move: '0%{transform:scale(.85)}50%{transform:scale(1.2)}100%{transform:scale(.85)}', around: '💖',
    title: { fr: 'Chat amoureux', en: 'Cat in love', de: 'Verliebte Katze', nl: 'Verliefde kat' } },
  { emoji: '😸', from: '#67e8f9', to: '#2563eb', move: '0%{transform:rotate(0)}100%{transform:rotate(360deg)}', around: '⭐',
    title: { fr: 'Chat qui fait la roue', en: 'Cartwheel cat', de: 'Katze schlägt Rad', nl: 'Kat die een radslag doet' } },
]
// child1's are 10 to 13, child2's 20 to 23.
export const SCARY = 11
export const gifsOf = (child: string) => CATS.map((_, i) => Number(child.replace('child', '')) * 10 + i)
export const gifTitle = (id: number, lang: Lang) => CATS[id % 10].title[lang]

function picture(id: number): string {
  const cat = CATS[id % 10] ?? CATS[0]
  const small = [[38, 52], [262, 60], [46, 176], [254, 172]].map(([x, y], i) => `<text class="s" style="animation-delay:-${i * 0.3}s" x="${x}" y="${y}" font-size="34">${cat.around}</text>`).join('')
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 200" width="300" height="200"><defs><linearGradient id="g" x2="1" y2="1"><stop stop-color="${cat.from}"/><stop offset="1" stop-color="${cat.to}"/></linearGradient></defs>
<style>text{text-anchor:middle;dominant-baseline:central;transform-box:fill-box;transform-origin:center}.c{animation:c 1.1s ease-in-out infinite}.s{animation:s 1.2s ease-in-out infinite alternate}@keyframes c{${cat.move}}@keyframes s{to{transform:translateY(-12px) rotate(20deg)}}</style>
<rect width="300" height="200" rx="18" fill="url(#g)"/>${small}<text class="c" x="150" y="106" font-size="104">${cat.emoji}</text></svg>`
  return `data:image/svg+xml,${encodeURIComponent(svg)}`
}

/** Pictures don't go through fetch(): the apps' addresses of a GIF's file are answered here, when the app sets them. */
export function installGifPictures(): void {
  const swap = (address: string) => {
    const id = /\/gifs\/(?:pending\/)?(\d+)\/file$/.exec(address)?.[1]
    return id ? picture(Number(id)) : address
  }
  // React writes the attribute, then the property once the picture is on the page.
  const images = HTMLImageElement.prototype
  const setAttribute = Element.prototype.setAttribute
  images.setAttribute = function (name: string, value: string) { setAttribute.call(this, name, name === 'src' ? swap(value) : value) }
  const src = Object.getOwnPropertyDescriptor(images, 'src')!
  Object.defineProperty(images, 'src', { ...src, set(this: HTMLImageElement, value: string) { src.set!.call(this, swap(value)) } })
}
