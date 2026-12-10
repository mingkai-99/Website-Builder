(() => {
  const opener = document.querySelector('[data-menu-reader-open]');
  const dialog = document.querySelector('#menu-reader');
  if (!opener || !dialog) return;
  const get = name => dialog.querySelector(`[data-reader-${name}]`);
  const pages = [...dialog.querySelectorAll('[data-reader-page]')].map(node => node.dataset.readerPage);
  if (!pages.length) return;
  const viewport = get('viewport'), image = get('image'), stage = get('stage');
  const prev = get('prev'), next = get('next'), count = get('count');
  const zoomIn = get('in'), zoomOut = get('out'), reset = get('reset'), close = get('close');
  const status = get('status'), zoomLabel = get('zoom');
  let page = 0, zoom = 1, baseWidth = 0, returnFocus, bodyOverflow, rootOverflow;
  const pointers = new Map();
  const clamp = (value, min, max) => Math.max(min, Math.min(max, value));

  function layout() {
    if (!dialog.open) return;
    const ratio = image.naturalWidth && image.naturalHeight ? image.naturalHeight / image.naturalWidth : 1;
    baseWidth = Math.min(viewport.clientWidth, viewport.clientHeight / ratio);
    const width = baseWidth * zoom;
    const height = width * ratio;
    image.style.width = width + 'px';
    image.style.height = height + 'px';
    stage.style.width = Math.max(viewport.clientWidth, width) + 'px';
    stage.style.height = Math.max(viewport.clientHeight, height) + 'px';
    zoomLabel.textContent = Math.round(zoom * 100) + '%';
    zoomOut.disabled = zoom <= 1;
    zoomIn.disabled = zoom >= 4;
  }

  // Keep the image point beneath the gesture's center fixed as its scale changes.
  function setZoom(value, from, to = from) {
    const rect = viewport.getBoundingClientRect();
    from ||= { x: rect.left + viewport.clientWidth / 2, y: rect.top + viewport.clientHeight / 2 };
    to ||= from;
    const oldWidth = baseWidth * zoom;
    const oldHeight = parseFloat(image.style.height) || oldWidth;
    const imageX = (viewport.scrollLeft + from.x - rect.left - Math.max(0, (viewport.clientWidth - oldWidth) / 2)) / (oldWidth || 1);
    const imageY = (viewport.scrollTop + from.y - rect.top - Math.max(0, (viewport.clientHeight - oldHeight) / 2)) / (oldWidth || 1);
    zoom = clamp(value, 1, 4);
    layout();
    const width = baseWidth * zoom;
    viewport.scrollLeft = imageX * width + Math.max(0, (viewport.clientWidth - width) / 2) - (to.x - rect.left);
    viewport.scrollTop = imageY * width + Math.max(0, (viewport.clientHeight - parseFloat(image.style.height)) / 2) - (to.y - rect.top);
  }

  function resetView() {
    pointers.clear();
    zoom = 1;
    layout();
    viewport.scrollLeft = 0;
    viewport.scrollTop = 0;
  }

  function show(index) {
    page = clamp(index, 0, pages.length - 1);
    image.style.visibility = 'hidden';
    status.textContent = 'Loading page…';
    image.alt = `Menu page ${page + 1} of ${pages.length}`;
    image.src = pages[page];
    count.textContent = `Page ${page + 1} of ${pages.length}`;
    prev.disabled = page === 0;
    next.disabled = page === pages.length - 1;
    resetView();
    if (image.complete && image.naturalWidth) loaded();
  }

  function loaded() {
    image.style.visibility = 'visible';
    status.textContent = '';
    layout();
  }
  image.addEventListener('load', loaded);
  image.addEventListener('error', () => {
    image.style.visibility = 'hidden';
    status.textContent = 'This page could not load. Try another page or close and reopen the menu.';
  });

  opener.addEventListener('click', () => {
    if (dialog.open) return;
    returnFocus = document.activeElement;
    bodyOverflow = document.body.style.overflow;
    rootOverflow = document.documentElement.style.overflow;
    dialog.showModal();
    document.body.style.overflow = 'hidden';
    document.documentElement.style.overflow = 'hidden';
    const viewer = document.querySelector('.uploaded-menu-book, .uploaded-menu-single');
    const index = Number(viewer?.dataset.currentPage || 0);
    show(Number.isInteger(index) ? index : 0);
    close.focus();
  });
  close.addEventListener('click', () => dialog.close());
  dialog.addEventListener('cancel', event => { event.preventDefault(); dialog.close(); });
  dialog.addEventListener('close', () => {
    pointers.clear();
    document.body.style.overflow = bodyOverflow;
    document.documentElement.style.overflow = rootOverflow;
    returnFocus?.focus({ preventScroll: true });
  });
  prev.addEventListener('click', () => show(page - 1));
  next.addEventListener('click', () => show(page + 1));
  zoomIn.addEventListener('click', () => setZoom(zoom + 0.5));
  zoomOut.addEventListener('click', () => setZoom(zoom - 0.5));
  reset.addEventListener('click', resetView);
  dialog.addEventListener('keydown', event => {
    if (event.key === 'Tab') {
      const controls = [...dialog.querySelectorAll('button:not(:disabled), [tabindex="0"]')];
      const first = controls[0], last = controls[controls.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
      return;
    }
    if (event.altKey || event.ctrlKey || event.metaKey) return;
    if (event.shiftKey && ['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown'].includes(event.key)) {
      event.preventDefault();
      viewport.scrollLeft += event.key === 'ArrowLeft' ? -80 : event.key === 'ArrowRight' ? 80 : 0;
      viewport.scrollTop += event.key === 'ArrowUp' ? -80 : event.key === 'ArrowDown' ? 80 : 0;
      return;
    }
    if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
      event.preventDefault();
      show(page + (event.key === 'ArrowRight' ? 1 : -1));
    }
  });

  const center = pair => ({ x: (pair[0].x + pair[1].x) / 2, y: (pair[0].y + pair[1].y) / 2 });
  const distance = pair => Math.hypot(pair[0].x - pair[1].x, pair[0].y - pair[1].y);
  viewport.addEventListener('pointerdown', event => {
    if (event.button !== 0) return;
    pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
    viewport.setPointerCapture(event.pointerId);
  });
  viewport.addEventListener('pointermove', event => {
    const previous = pointers.get(event.pointerId);
    if (!previous) return;
    event.preventDefault();
    const before = [...pointers.values()].slice(0, 2);
    pointers.set(event.pointerId, { x: event.clientX, y: event.clientY });
    if (pointers.size >= 2) {
      const after = [...pointers.values()].slice(0, 2);
      const span = distance(before);
      if (span > 0) setZoom(zoom * distance(after) / span, center(before), center(after));
    } else {
      viewport.scrollLeft += previous.x - event.clientX;
      viewport.scrollTop += previous.y - event.clientY;
    }
  });
  const release = event => pointers.delete(event.pointerId);
  viewport.addEventListener('pointerup', release);
  viewport.addEventListener('pointercancel', release);
  viewport.addEventListener('lostpointercapture', release);
  window.addEventListener('resize', layout);
  if (typeof ResizeObserver !== 'undefined') new ResizeObserver(layout).observe(viewport);
})();
