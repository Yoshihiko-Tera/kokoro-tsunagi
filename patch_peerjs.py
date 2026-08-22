import os
import re

html = open('index.html', 'r', encoding='utf-8').read()

# Replace socket.io with peerjs
html = html.replace('<script src="/socket.io/socket.io.js"></script>', '<script src="https://unpkg.com/peerjs@1.5.2/dist/peerjs.min.js"></script>')

multiplayer_start_marker = '// --- Multiplayer State ---'
multiplayer_end_marker = 'function renderBoardClient() {'

peerjs_logic = '''// --- Multiplayer State ---
let peer = null;
let hostConnections = [];
let myConnection = null;
let isMultiplayer = false;
let isHost = false;
let myRoomCode = '';

function handleNetworkData(payload, conn) {
  const type = payload.type;
  const data = payload.data;
  
  if (isHost) {
    if (type === 'joinRoom') {
      players.push({ id: data.peerId, name: data.name, hand: [], isCpu: false, avatar: data.avatar || avatarList[0] });
      hostConnections.push(conn);
      
      const list = document.getElementById('host-players-list');
      const div = document.createElement('div');
      div.style.display = "flex"; div.style.alignItems = "center"; div.style.justifyContent = "center"; div.style.gap = "0.5rem";
      div.innerHTML = `<img src="${data.avatar || avatarList[0]}" style="width:32px; height:32px; border-radius:50%; object-fit:cover;"> ${data.name} が参加しました`;
      list.appendChild(div);
      showToast(`👤 ${data.name} が参加しました！`);
      
    } else if (type === 'remotePlayCard') {
      if (turnIndex === data.playerIdx) playCard(data.playerIdx, data.cardIdx);
    } else if (type === 'remoteDrawCard') {
      if (turnIndex === data.playerIdx) drawCardPlayer();
    } else if (type === 'remotePassTurn') {
      if (turnIndex === data.playerIdx) passTurn();
    } else if (type === 'remoteColorSelect') {
      if (turnIndex === data.playerIdx) selectColor(data.color);
    }
  } else {
    // Client
    if (type === 'gameStateUpdate') {
      turnIndex = data.turnIndex;
      playDirection = data.playDirection;
      discardPile = data.discardPile;
      players = data.players;
      hasDrawnThisTurn = data.hasDrawnThisTurn;
      
      document.getElementById('screen-lobby-join').style.display = 'none';
      document.getElementById('screen-game').style.display = 'flex';
      renderBoardClient();
    } else if (type === 'gameEnd') {
      endGame(data);
    }
  }
}

function openHostLobby() {
  document.getElementById('screen-menu').style.display = 'none';
  document.getElementById('screen-lobby-host').style.display = 'flex';
  document.getElementById('screen-lobby-join').style.display = 'none';
  document.getElementById('screen-game').style.display = 'none';
  document.getElementById('user-profile-btn').style.display = 'none';
  
  isMultiplayer = true;
  isHost = true;
  myRoomCode = Math.floor(1000 + Math.random() * 9000).toString();
  document.getElementById('room-pin').innerText = myRoomCode;
  
  if (peer) peer.destroy();
  peer = new Peer('kokoro-host-' + myRoomCode);
  hostConnections = [];
  
  peer.on('connection', (conn) => {
    conn.on('data', (data) => handleNetworkData(data, conn));
  });
  
  const currentUrl = new URL(window.location.href);
  currentUrl.searchParams.set('room', myRoomCode);
  if(typeof QRCode !== 'undefined') {
      QRCode.toCanvas(document.getElementById('qr-canvas'), currentUrl.href, { width: 200, margin: 2 });
  }
  
  players = [{ id: 'player', name: userProfile.name + ' (ホスト)', hand: [], isCpu: false, avatar: userProfile.avatar }];
  document.getElementById('host-players-list').innerHTML = `<div style="display:flex; align-items:center; justify-content:center; gap:0.5rem;"><img src="${userProfile.avatar}" style="width:32px; height:32px; border-radius:50%; object-fit:cover;"> ${userProfile.name} (ホスト)</div>`;
}

function openJoinLobby() {
  document.getElementById('screen-menu').style.display = 'none';
  document.getElementById('screen-lobby-host').style.display = 'none';
  document.getElementById('screen-lobby-join').style.display = 'flex';
  document.getElementById('screen-game').style.display = 'none';
  document.getElementById('user-profile-btn').style.display = 'none';
  
  isMultiplayer = true;
  isHost = false;
  document.getElementById('join-name').value = userProfile.name;
  
  const params = new URLSearchParams(window.location.search);
  if (params.has('room')) {
    document.getElementById('join-pin').value = params.get('room');
  }
}

function joinRoom() {
  const pin = document.getElementById('join-pin').value;
  const name = document.getElementById('join-name').value || 'ゲスト';
  if (pin.length < 4) return alert('4ケタの数字を入れてね');
  
  myRoomCode = pin;
  document.getElementById('join-status').innerText = '⏳ ホストに接続しています...';
  
  if (peer) peer.destroy();
  peer = new Peer();
  
  peer.on('open', (id) => {
    myConnection = peer.connect('kokoro-host-' + pin);
    myConnection.on('open', () => {
      myConnection.send({ type: 'joinRoom', data: { name: name, avatar: userProfile.avatar, peerId: id } });
      document.getElementById('join-status').innerText = '⏳ ホストがゲームを始めるのを待っています...';
    });
    myConnection.on('data', (data) => handleNetworkData(data));
  });
}

function startMultiplayerGame() {
  document.getElementById('screen-lobby-host').style.display = 'none';
  document.getElementById('screen-game').style.display = 'flex';
  
  while (players.length < 4) {
    const i = players.length;
    players.push({ id: `cpu${i}`, name: ['たける', 'けんた', 'さくら'][i-1] || `CPU${i}`, hand: [], isCpu: true, avatar: avatarList[i % 3] });
  }
  
  deck = JSON.parse(JSON.stringify(DECK_TEMPLATE));
  deck.sort(() => Math.random() - 0.5);
  discardPile = [];
  
  for (let i = 0; i < 7; i++) {
    players.forEach(p => p.hand.push(deck.pop()));
  }
  
  let top = deck.pop();
  while(top.action) {
    deck.unshift(top);
    top = deck.pop();
  }
  discardPile.push(top);
  
  turnIndex = 0;
  playDirection = 1;
  hasDrawnThisTurn = false;
  
  renderBoard();
  broadcastState();
  startTurn();
}

function broadcastState() {
  if (isMultiplayer && isHost) {
    const state = { turnIndex, playDirection, discardPile, players, hasDrawnThisTurn };
    hostConnections.forEach(conn => {
       if (conn && conn.open) {
          conn.send({ type: 'gameStateUpdate', data: state });
       }
    });
  }
}

window.clientPlayCard = function(idx) {
  const myId = peer ? peer.id : null;
  if (turnIndex !== players.findIndex(p => p.id === myId)) return;
  if (window.isProcessingAction) return;
  
  const myHand = players[turnIndex].hand;
  if (!isPlayable(myHand[idx])) return;
  
  window.isProcessingAction = true;
  if (myConnection && myConnection.open) myConnection.send({ type: 'remotePlayCard', data: { playerIdx: turnIndex, cardIdx: idx } });
}
window.clientDrawCard = function() {
  const myId = peer ? peer.id : null;
  if (turnIndex !== players.findIndex(p => p.id === myId)) return;
  if (myConnection && myConnection.open) myConnection.send({ type: 'remoteDrawCard', data: { playerIdx: turnIndex } });
}
window.clientPassTurn = function() {
  if (myConnection && myConnection.open) myConnection.send({ type: 'remotePassTurn', data: { playerIdx: turnIndex } });
}
window.clientSelectColor = function(col) {
  document.getElementById('color-modal').classList.remove('open');
  if (myConnection && myConnection.open) myConnection.send({ type: 'remoteColorSelect', data: { playerIdx: turnIndex, color: col } });
}

function renderBoardClient() {
'''

idx_start = html.find(multiplayer_start_marker)
idx_end = html.find(multiplayer_end_marker)

if idx_start != -1 and idx_end != -1:
    html = html[:idx_start] + peerjs_logic + html[idx_end:]

html = html.replace('''if (isMultiplayer && isHost && socket) {
    socket.emit('relay', myRoomCode, 'gameEnd', winner);
  }''', '''if (isMultiplayer && isHost) {
    hostConnections.forEach(conn => {
       if (conn && conn.open) conn.send({ type: 'gameEnd', data: winner });
    });
  }''')

html = html.replace('const myIdx = players.findIndex(p => p.id === socket.id);', 'const myId = peer ? peer.id : null;\n  const myIdx = players.findIndex(p => p.id === myId);')

open('index.html', 'w', encoding='utf-8').write(html)
