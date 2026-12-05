// Primeros planos (mejora habitual MR): en las escenas con objetos recortados (baldosas con flags.<módulo>.primerPlano = base, y
// elevación = base × 100), cada ficha toma la elevación de sus pies (altura en la escena × 100). Quien tiene los pies por encima de
// la base de un objeto está detrás y queda tapado; quien los tiene por debajo, delante y encima. Sin dependencias: copiable a otro
// módulo cambiando ID.
const ID = "mr-eidolon";
const OPT = "mrPrimerPlano";

const tienePrimerPlano = scene => !!scene?.tiles?.some(t => t.flags?.[ID]?.primerPlano !== undefined);

function elevacionPies(scene, x, y, height) {
  const d = scene.dimensions;
  const pies = y + height * (d.size || scene.grid.size) - d.sceneY;
  return Math.round(Math.min(Math.max(pies / d.sceneHeight, 0), 1) * 10000) / 100;
}

export function registrarPrimerPlano() {
  Hooks.on("preCreateToken", token => {
    if (!tienePrimerPlano(token.parent)) return;
    token.updateSource({ elevation: elevacionPies(token.parent, token._source.x, token._source.y, token._source.height) });
  });
  // Al moverse o cambiar de tamaño (MR- Dirección reescala por profundidad), lo actualiza quien hizo el cambio.
  Hooks.on("updateToken", (token, ch, opts, userId) => {
    if (opts?.[OPT] || userId !== game.user.id || !token.isOwner) return;
    if (ch.x === undefined && ch.y === undefined && ch.height === undefined) return;
    if (!tienePrimerPlano(token.parent)) return;
    const s = token._source, e = elevacionPies(token.parent, s.x, s.y, s.height);
    if (Math.abs(e - s.elevation) < 0.05) return;
    token.update({ elevation: e }, { [OPT]: true, animate: false }).catch(err => console.warn(`${ID} | primer plano`, err));
  });
  // La elevación es solo para ordenar: que no aparezca su número junto a la ficha.
  Hooks.on("refreshToken", t => {
    if (t.tooltip && tienePrimerPlano(t.document.parent)) t.tooltip.visible = false;
  });
}
