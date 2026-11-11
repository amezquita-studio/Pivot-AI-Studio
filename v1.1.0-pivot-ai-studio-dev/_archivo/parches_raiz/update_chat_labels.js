const fs = require('fs');
const path = require('path');

// 1. Rename 'IA Studio' to 'Pivot AI' in Python files
function replaceInFile(filePath) {
    if (!fs.existsSync(filePath)) return;
    let content = fs.readFileSync(filePath, 'utf8');
    let original = content;
    
    content = content.replace(/IA Studio/g, 'Pivot AI');
    content = content.replace(/AI Studio/g, 'Pivot AI');
    
    if (content !== original) {
        fs.writeFileSync(filePath, content, 'utf8');
        console.log(`Updated Python: ${filePath}`);
    }
}

const dir = 'C:/Users/soyjh/Documents/pivot-ai-studio';
const pyFiles = fs.readdirSync(dir).filter(f => f.endsWith('.py'));
pyFiles.forEach(f => replaceInFile(path.join(dir, f)));

// 2. Change "Asistente de Edición" to "Pivot AI Studio" and add SVG logo in main.js
const mainJsPath = path.join(dir, 'premiere-mcp-bridge', 'js', 'main.js');
if (fs.existsSync(mainJsPath)) {
    let jsContent = fs.readFileSync(mainJsPath, 'utf8');
    let jsOriginal = jsContent;

    // Replace the chat label texts
    jsContent = jsContent.replace(
        /\\u2728 Asistente de Edici\\u00F3n/g,
        '<img src="../logo-pivot-animated.svg" width="14" height="14" style="vertical-align: middle; margin-right: 4px;"> Pivot AI Studio'
    );
    
    // There's a backup with bad encoding character we saw in grep
    jsContent = jsContent.replace(
        /\\u2728 Asistente de Edicin/g,
        '<img src="../logo-pivot-animated.svg" width="14" height="14" style="vertical-align: middle; margin-right: 4px;"> Pivot AI Studio'
    );
    
    // Sometimes it's written literal
    jsContent = jsContent.replace(
        /✨ Asistente de Edición/g,
        '<img src="../logo-pivot-animated.svg" width="14" height="14" style="vertical-align: middle; margin-right: 4px;"> Pivot AI Studio'
    );

    if (jsContent !== jsOriginal) {
        fs.writeFileSync(mainJsPath, jsContent, 'utf8');
        console.log(`Updated JS: ${mainJsPath}`);
    } else {
        console.log(`No changes needed in JS or pattern not matched.`);
    }
}

console.log('Done modifying backend and chat labels!');
