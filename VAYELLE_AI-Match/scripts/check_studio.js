const { spawn } = require('child_process');

const chrome = spawn('C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe', [
  '--headless=new',
  '--remote-debugging-port=9223',
  '--no-sandbox',
  '--disable-gpu',
  'about:blank'
]);

setTimeout(async () => {
  try {
    const res = await fetch('http://127.0.0.1:9223/json');
    const tabs = await res.json();
    const ws = new WebSocket(tabs[0].webSocketDebuggerUrl);
    
    ws.onopen = () => {
      ws.send(JSON.stringify({ id: 1, method: 'Runtime.enable' }));
      ws.send(JSON.stringify({ id: 2, method: 'Log.enable' }));
      ws.send(JSON.stringify({ id: 3, method: 'Page.enable' }));
      ws.send(JSON.stringify({ id: 4, method: 'Page.navigate', params: { url: 'http://127.0.0.1:5000/studio?shoe_id=urban-runner' } }));
    };

    ws.onmessage = async (event) => {
      const msg = JSON.parse(event.data);
      if (msg.method === 'Runtime.consoleAPICalled') {
        console.log('CONSOLE:', msg.params.args.map(a => a.value !== undefined ? a.value : a.description).join(' '));
      }
      if (msg.method === 'Runtime.exceptionThrown') {
        console.error('EXCEPTION:', JSON.stringify(msg.params.exceptionDetails));
      }
      if (msg.method === 'Page.loadEventFired') {
        setTimeout(() => {
          ws.send(JSON.stringify({
            id: 10,
            method: 'Runtime.evaluate',
            params: {
              expression: `
                (() => {
                  console.log("SERVER_SHOE:", JSON.stringify(SERVER_SHOE));
                  console.log("SERVER_DESIGN:", JSON.stringify(SERVER_DESIGN));
                  console.log("Initial designState.colors:", JSON.stringify(designState.colors));
                  
                  const svg1 = renderShoeArt({
                    colors: designState.colors,
                    soleId: designState.sole,
                    materialId: designState.material,
                    decos: [],
                    width: 480,
                    category: 'Sneakers'
                  });
                  console.log("Does SVG1 contain #E55B3C?", svg1.includes('#E55B3C') || svg1.includes('rgb('));

                  document.getElementById("col-upper").value = "#00FFFF";
                  updateDesign();
                  console.log("Updated designState.colors:", JSON.stringify(designState.colors));

                  const svg2 = renderShoeArt({
                    colors: designState.colors,
                    soleId: designState.sole,
                    materialId: designState.material,
                    decos: [],
                    width: 480,
                    category: 'Sneakers'
                  });
                  console.log("Does SVG2 contain #00FFFF?", svg2.includes('#00FFFF'));
                  console.log("Does SVG1 === SVG2?", svg1 === svg2);
                  
                  const objs = canvas.getObjects();
                  console.log("Canvas objects total:", objs.length);
                  objs.forEach((o, i) => {
                    console.log("Obj", i, "type:", o.type, "_isShoeBase:", o._isShoeBase, "visible:", o.visible, "opacity:", o.opacity);
                  });
                })()
              `
            }
          }));
        }, 1000);
      }
      if (msg.id === 10) {
        setTimeout(() => {
          chrome.kill();
          process.exit(0);
        }, 2000);
      }
    };
  } catch(e) {
    console.error(e);
    chrome.kill();
    process.exit(1);
  }
}, 1200);
