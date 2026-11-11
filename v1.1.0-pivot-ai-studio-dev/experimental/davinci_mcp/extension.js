// Archivo: extension.js
const vscode = require('vscode');
const { exec } = require('child_process');
const path = require('path');
const fs = require('fs');

const os = require('os');

// Variable global para no crear una pestaña nueva cada vez
let outputChannel;

function activate(context) {
    let disposable = vscode.commands.registerCommand('davinci.sendScript', () => {
        const editor = vscode.window.activeTextEditor;
        if (!editor) {
            vscode.window.showWarningMessage('Abre un script de Python primero.');
            return;
        }

        const scriptContent = editor.document.getText();
        const bridgePath = path.join(context.extensionPath, 'dv_bridge.py');

        // [MEJORA CRÍTICA]
        // En lugar de pasar todo el código como un argumento de texto en la terminal 
        // (lo cual fallaría con scripts largos o caracteres complejos por el límite de Windows),
        // guardamos el código temporalmente y le pasamos la ruta del archivo a bridge.py.
        const tempFilePath = path.join(os.tmpdir(), `davinci_script_${Date.now()}.py`);
        fs.writeFileSync(tempFilePath, scriptContent, 'utf8');

        // Comando para ejecutar el puente de Python pasándole el archivo temporal
        const command = `python "${bridgePath}" "${tempFilePath}"`;

        vscode.window.showInformationMessage('Ejecutando script en DaVinci Resolve...');

        // Solo creamos el canal de salida la primera vez
        if (!outputChannel) {
            outputChannel = vscode.window.createOutputChannel("DaVinci Resolve");
        }

        outputChannel.show(true); // El 'true' evita que nos quite el foco del editor
        outputChannel.appendLine(`\n--- Nueva Ejecución [${new Date().toLocaleTimeString()}] ---`);

        exec(command, (error, stdout, stderr) => {
            // Limpieza del archivo temporal para no dejar basura en el sistema
            if (fs.existsSync(tempFilePath)) {
                fs.unlinkSync(tempFilePath);
            }

            if (error) {
                vscode.window.showErrorMessage(`Error de ejecución: ${error.message}`);
                outputChannel.appendLine(`Error: ${error.message}`);
                return;
            }
            if (stderr) {
                vscode.window.showWarningMessage(`Revisa la salida. Hubo advertencias.`);
                outputChannel.appendLine(`Advertencia/Error Interno:\n${stderr}`);
            }

            // Mostrar la respuesta de DaVinci en el canal de salida
            outputChannel.appendLine(stdout);
        });
    });

    context.subscriptions.push(disposable);
}

function deactivate() { }

module.exports = { activate, deactivate };