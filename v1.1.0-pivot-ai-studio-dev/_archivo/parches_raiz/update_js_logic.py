import re

filepath = 'premiere-mcp-bridge/js/main.js'
with open(filepath, 'r', encoding='utf-8') as f:
    text = f.read()

# Add the UI logic at the end of the file
logic_js = """
// ====== UI LOGIC FOR CHAT / RECURSOS ======
document.addEventListener('DOMContentLoaded', () => {
    const modeSelect = document.getElementById('mode-select');
    const typeWrapper = document.getElementById('type-wrapper');
    const ratioWrapper = document.getElementById('ratio-wrapper');
    const resolutionWrapper = document.getElementById('resolution-wrapper');
    const typeSelect = document.getElementById('type-select');
    const ratioSelect = document.getElementById('ratio-select');
    const resolutionSelect = document.getElementById('resolution-select');

    function updateDropdowns() {
        if (!modeSelect) return;
        
        if (modeSelect.value === 'chat') {
            typeWrapper.style.display = 'none';
            ratioWrapper.style.display = 'none';
            resolutionWrapper.style.display = 'none';
        } else {
            typeWrapper.style.display = 'inline-block';
            ratioWrapper.style.display = 'inline-block';
            resolutionWrapper.style.display = 'inline-block';

            if (typeSelect.value === 'audio') {
                ratioSelect.innerHTML = `
                    <option value="femenina" selected>Femenina</option>
                    <option value="masculina">Masculina</option>
                `;
                resolutionSelect.innerHTML = `
                    <option value="conversacion" selected>Conversación</option>
                    <option value="narracion">Narración</option>
                    <option value="personaje">Personaje</option>
                    <option value="redes sociales">Redes Sociales</option>
                    <option value="educativo">Educativo</option>
                    <option value="anuncio">Anuncio</option>
                    <option value="entretenimiento">Entretenimiento</option>
                `;
            } else {
                ratioSelect.innerHTML = `
                    <option value="16:9" selected>16:9</option>
                    <option value="9:16">9:16</option>
                    <option value="1:1">1:1</option>
                `;
                resolutionSelect.innerHTML = `
                    <option value="1080p" selected>1080p</option>
                    <option value="2K">2K</option>
                    <option value="4K">4K</option>
                `;
            }
        }
    }

    if (modeSelect) modeSelect.addEventListener('change', updateDropdowns);
    if (typeSelect) typeSelect.addEventListener('change', updateDropdowns);
    
    // Init state
    updateDropdowns();
});
"""

if "// ====== UI LOGIC FOR CHAT / RECURSOS ======" not in text:
    text = text + "\n" + logic_js
    
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(text)
    print("Added UI logic to main.js!")
else:
    print("Logic already exists in main.js!")

