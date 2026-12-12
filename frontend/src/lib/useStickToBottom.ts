import { useEffect, useRef } from 'react'

/**
 * Keeps the nearest scrolling panel body pinned to the bottom while new content streams in,
 * unless the operator has scrolled up to read something.
 */
export function useStickToBottom<T extends HTMLElement>(dep: unknown) {
  const ref = useRef<T>(null)
  const pinned = useRef(true)

  useEffect(() => {
    const box = ref.current?.closest<HTMLElement>('[data-scroll]')
    if (!box) return
    const onScroll = () => {
      pinned.current = box.scrollHeight - box.scrollTop - box.clientHeight < 24
    }
    box.addEventListener('scroll', onScroll)
    return () => box.removeEventListener('scroll', onScroll)
  }, [])

  useEffect(() => {
    const box = ref.current?.closest<HTMLElement>('[data-scroll]')
    if (box && pinned.current) box.scrollTop = box.scrollHeight
  }, [dep])

  return ref
}
