// Solo recibe avisos y abre la app al tocarlos (adaptado de Foja).
// A propósito no guarda nada en el teléfono: no hay datos de menores sin conexión.
"use strict";

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (e) => e.waitUntil(self.clients.claim()));

self.addEventListener("push", (e) => {
  let datos = {};
  try {
    datos = e.data ? e.data.json() : {};
  } catch {
    datos = {};
  }
  e.waitUntil(self.registration.showNotification(datos.titulo || "Aviso", {
    body: datos.cuerpo || "",
    icon: "/static/iconos/icon-192.png",
    tag: datos.etiqueta || undefined,
    data: { url: datos.url || "/" },
  }));
});

self.addEventListener("notificationclick", (e) => {
  e.notification.close();
  // Solo direcciones propias: nunca se abre otro sitio desde un aviso.
  const destino = new URL(e.notification.data?.url || "/", self.location.origin);
  const url = destino.origin === self.location.origin ? destino.href : self.location.origin;
  e.waitUntil((async () => {
    const abiertas = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
    for (const ventana of abiertas) {
      if (new URL(ventana.url).origin === self.location.origin) {
        await ventana.focus();
        return ventana.navigate(url);
      }
    }
    return self.clients.openWindow(url);
  })());
});
