const fs = require('fs');

function fixHtml(file) {
    let content = fs.readFileSync(file, 'utf8');

    const ytPopupStart = content.indexOf('<div style="display: flex; justify-content: space-between; align-items: flex-start;">');
    const ytPopupEnd = content.indexOf('<div class="input-tools-right">');
    
    if (ytPopupStart > -1 && ytPopupEnd > -1) {
        const correctYtPopup = `<div style="display: flex; justify-content: space-between; align-items: flex-start;">
                            <div style="display: flex; align-items: center; gap: 12px;">
                                <img id="dash-yt-thumb" src=""
                                    style="width: 40px; height: 40px; border-radius: 50%; object-fit: cover; border: 2px solid #ff0000;">
                                <div>
                                    <div id="dash-yt-name"
                                        style="font-size: 14px; color: #fff; font-weight: 600; width: 140px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;">
                                        Nombre del Canal</div>
                                    <div id="dash-yt-views" style="font-size: 11px; color: #aaa;">👁️ - Vistas Totales
                                    </div>
                                </div>
                            </div>

                            <!-- Auth Request Button (Top Right) -->
                            <div id="dash-yt-auth-container" style="text-align: right; flex-shrink: 0;">
                                <button id="dash-auth-btn" class="tool-btn"
                                    style="background-color: #0e639c; color: white; border-radius: 6px; padding: 4px 8px; font-size: 10px; height: 24px; line-height: 16px; width: auto;"
                                    title="Inicia sesión para ver países y edades">
                                    🔗 Conectar
                                </button>
                            </div>
                        </div>

                        <!-- Stats Row -->
                        <div style="display: flex; gap: 8px;">
                            <div
                                style="flex: 1; background: #2d2d2d; border-radius: 8px; padding: 8px; text-align: center;">
                                <div style="font-size: 10px; color: #888;">SUSCRIPTORES</div>
                                <div id="dash-yt-subs" style="font-size: 14px; color: #fff; font-weight: bold;">-</div>
                            </div>
                            <div
                                style="flex: 1; background: #2d2d2d; border-radius: 8px; padding: 8px; text-align: center;">
                                <div style="font-size: 10px; color: #888;">VIDEOS</div>
                                <div id="dash-yt-vids" style="font-size: 14px; color: #fff; font-weight: bold;">-</div>
                            </div>
                        </div>

                        <!-- Analytics Container (solo visible tras conectar) -->
                        <div id="dash-yt-analytics" style="display: none; flex-direction: column; gap: 8px;">

                            <!-- Métricas Principales 365d -->
                            <div style="background: #2d2d2d; border-radius: 8px; padding: 10px;">
                                <div
                                    style="font-size: 11px; color: #fff; font-weight: 500; border-bottom: 1px solid #444; padding-bottom: 4px; margin-bottom: 8px; display: flex; justify-content: space-between;">
                                    <span>📊 Métricas Principales</span>
                                    <span style="font-size: 10px; color: #888;">Últimos 365 días</span>
                                </div>
                                <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 6px;">
                                    <div>
                                        <div style="font-size: 9px; color: #888;">⏱️ TIEMPO VISUALIZACIÓN</div>
                                        <div id="dash-watch-hours"
                                            style="font-size: 13px; color: #4fc3f7; font-weight: bold;">-</div>
                                    </div>
                                    <div>
                                        <div style="font-size: 9px; color: #888;">⏱️ DURACIÓN MEDIA</div>
                                        <div id="dash-avg-duration"
                                            style="font-size: 13px; color: #81c784; font-weight: bold;">-</div>
                                    </div>
                                    <div>
                                        <div style="font-size: 9px; color: #888;">👁️ VISTAS (365D)</div>
                                        <div id="dash-views-365"
                                            style="font-size: 13px; color: #fff; font-weight: bold;">-</div>
                                    </div>
                                    <div>
                                        <div style="font-size: 9px; color: #888;">📈 SUBS GANADOS</div>
                                        <div id="dash-subs-gained"
                                            style="font-size: 13px; color: #aed581; font-weight: bold;">-</div>
                                    </div>
                                </div>
                            </div>

                            <!-- Últimos 28 días -->
                            <div style="background: #2d2d2d; border-radius: 8px; padding: 10px;">
                                <div
                                    style="font-size: 11px; color: #fff; font-weight: 500; border-bottom: 1px solid #444; padding-bottom: 4px; margin-bottom: 8px;">
                                    📅 Últimos 28 días
                                </div>
                                <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 6px;">
                                    <div>
                                        <div style="font-size: 9px; color: #888;">👁️ VISTAS</div>
                                        <div id="dash-views-28" style="font-size: 13px; color: #fff;">-</div>
                                    </div>
                                    <div>
                                        <div style="font-size: 9px; color: #888;">⏱️ WATCH TIME</div>
                                        <div id="dash-watch-28" style="font-size: 13px; color: #4fc3f7;">-</div>
                                    </div>
                                    <div>
                                        <div style="font-size: 9px; color: #888;">⏱️ DURACIÓN MEDIA</div>
                                        <div id="dash-avg-28" style="font-size: 13px; color: #81c784;">-</div>
                                    </div>
                                    <div>
                                        <div style="font-size: 9px; color: #888;">🚀 NUEVOS SUBS</div>
                                        <div id="dash-subs-28" style="font-size: 13px; color: #aed581;">-</div>
                                    </div>
                                </div>
                            </div>

                            <!-- Audiencia: Suscritos vs No suscritos -->
                            <div style="background: #2d2d2d; border-radius: 8px; padding: 10px;">
                                <div
                                    style="font-size: 11px; color: #fff; font-weight: 500; border-bottom: 1px solid #444; padding-bottom: 4px; margin-bottom: 8px;">
                                    👥 Audiencia
                                </div>
                                <div style="display: flex; gap: 8px; align-items: center;">
                                    <div style="flex: 1; text-align: center;">
                                        <div style="font-size: 9px; color: #888;">SUSCRITOS</div>
                                        <div id="dash-audience-sub"
                                            style="font-size: 16px; color: #4caf50; font-weight: bold;">-</div>
                                    </div>
                                    <div style="width: 1px; height: 24px; background: #444;"></div>
                                    <div style="flex: 1; text-align: center;">
                                        <div style="font-size: 9px; color: #888;">NO SUSCRITOS</div>
                                        <div id="dash-audience-unsub"
                                            style="font-size: 16px; color: #ff9800; font-weight: bold;">-</div>
                                    </div>
                                </div>
                            </div>

                            <!-- Tipo de contenido -->
                            <div style="background: #2d2d2d; border-radius: 8px; padding: 10px;">
                                <div
                                    style="font-size: 11px; color: #fff; font-weight: 500; border-bottom: 1px solid #444; padding-bottom: 4px; margin-bottom: 8px;">
                                    🎬 Tipo de Contenido <span style="font-size: 9px; color: #666;">(últimos 50)</span>
                                </div>
                                <div style="display: flex; gap: 6px;">
                                    <div
                                        style="flex: 1; background: #383838; border-radius: 6px; padding: 6px; text-align: center;">
                                        <div style="font-size: 9px; color: #888;">📹 VIDEOS</div>
                                        <div id="dash-count-regular"
                                            style="font-size: 14px; color: #fff; font-weight: bold;">-</div>
                                    </div>
                                    <div
                                        style="flex: 1; background: #383838; border-radius: 6px; padding: 6px; text-align: center;">
                                        <div style="font-size: 9px; color: #888;">📱 SHORTS</div>
                                        <div id="dash-count-shorts"
                                            style="font-size: 14px; color: #e040fb; font-weight: bold;">-</div>
                                    </div>
                                    <div
                                        style="flex: 1; background: #383838; border-radius: 6px; padding: 6px; text-align: center;">
                                        <div style="font-size: 9px; color: #888;">🔴 LIVES</div>
                                        <div id="dash-count-lives"
                                            style="font-size: 14px; color: #f44336; font-weight: bold;">-</div>
                                    </div>
                                </div>
                            </div>

                            <!-- Top Videos por Subs -->
                            <div style="background: #2d2d2d; border-radius: 8px; padding: 10px;">
                                <div
                                    style="font-size: 11px; color: #fff; font-weight: 500; border-bottom: 1px solid #444; padding-bottom: 4px; margin-bottom: 8px;">
                                    🏆 Top Videos (por suscriptores ganados)
                                </div>
                                <div id="dash-top-videos"
                                    style="display: flex; flex-direction: column; gap: 4px; max-height: 120px; overflow-y: auto;">
                                </div>
                            </div>

                            <!-- Países -->
                            <div style="background: #2d2d2d; border-radius: 8px; padding: 10px;">
                                <div
                                    style="font-size: 11px; color: #fff; font-weight: 500; border-bottom: 1px solid #444; padding-bottom: 4px; margin-bottom: 8px;">
                                    🌍 Top Países
                                </div>
                                <div id="dash-countries-list" style="display: flex; flex-direction: column; gap: 3px;">
                                </div>
                            </div>

                            <!-- Edad y Demografía -->
                            <div style="background: #2d2d2d; border-radius: 8px; padding: 10px;">
                                <div
                                    style="font-size: 11px; color: #fff; font-weight: 500; border-bottom: 1px solid #444; padding-bottom: 4px; margin-bottom: 8px;">
                                    👤 Grupos de Edad
                                </div>
                                <div id="dash-age-groups" style="display: flex; flex-direction: column; gap: 3px;">
                                </div>
                            </div>

                            <!-- Fuentes de Tráfico -->
                            <div style="background: #2d2d2d; border-radius: 8px; padding: 10px;">
                                <div
                                    style="font-size: 11px; color: #fff; font-weight: 500; border-bottom: 1px solid #444; padding-bottom: 4px; margin-bottom: 8px;">
                                    🔗 Fuentes de Tráfico
                                </div>
                                <div id="dash-traffic-sources" style="display: flex; flex-direction: column; gap: 3px;">
                                </div>
                            </div>

                            <!-- Dispositivos -->
                            <div style="background: #2d2d2d; border-radius: 8px; padding: 10px;">
                                <div
                                    style="font-size: 11px; color: #fff; font-weight: 500; border-bottom: 1px solid #444; padding-bottom: 4px; margin-bottom: 8px;">
                                    📱 Dispositivos
                                </div>
                                <div id="dash-devices" style="display: flex; flex-wrap: wrap; gap: 6px;">
                                </div>
                            </div>

                        </div>

                        <!-- Demographics row legacy (hidden, replaced by above) -->
                        <div id="dash-yt-demographics" style="display: none;">
                        </div>

                        <!-- Actions -->
                        <div style="display: flex; flex-direction: column; gap: 8px; margin-top: 4px;">
                            <button id="dash-analyze-btn" class="tool-btn"
                                style="background-color: #ff0000; color: white; width: 100%; border-radius: 8px; justify-content: center; padding: 8px;">
                                📊 Estrategia YouTube
                            </button>
                            <button id="dash-ideas-btn" class="tool-btn"
                                style="background-color: #333; color: white; width: 100%; border-radius: 8px; justify-content: center; padding: 8px;">
                                💡 Generar Ideas de Nicho
                            </button>
                        </div>
                    </div>
                </div>

                `;
        content = content.substring(0, ytPopupStart) + correctYtPopup + content.substring(ytPopupEnd);
    }
    
    // Quick fix for 8px 24px box-shadow bug (because of `8p👥24p👥`) and `border: 1p👥solid` around line 357
    content = content.replace(/1p👥solid/g, '1px solid');
    content = content.replace(/8p👥24p👥rgba/g, '8px 24px rgba');
    content = content.replace(/2p👥solid/g, '2px solid');

    fs.writeFileSync(file, content, 'utf8');
}

fixHtml('C:/Users/soyjh/Documents/premiere-code-studio/premiere-mcp-bridge/index.html');
fixHtml('C:/Users/soyjh/Documents/ia-editor-pro/premiere-mcp-bridge/index.html');

console.log('Fixed YouTube dashboard exactly!');
