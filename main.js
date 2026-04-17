import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';

class GhibliWorld {
    constructor() {
        this.container = document.getElementById('canvas-container');
        this.data = [];
        this.avatars = [];
        this.mixers = [];
        this.leaves = [];
        this.clock = new THREE.Clock();

        this.init();
    }

    async init() {
        this.setupScene();
        this.setupLights();
        
        await this.loadData();
        this.renderLeaderboard();
        
        await this.createLayers();
        // await this.loadCharacters();
        
        this.animate();
        this.handleResize();
    }

    setupScene() {
        this.scene = new THREE.Scene();
        this.scene.background = new THREE.Color(0xdceefb);

        // Orthographic camera for clean 2D layering
        this.updateCamera();

        this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
        this.renderer.setSize(window.innerWidth, window.innerHeight);
        this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
        this.renderer.outputColorSpace = THREE.SRGBColorSpace;
        this.container.appendChild(this.renderer.domElement);
    }

    setupLights() {
        const ambientLight = new THREE.AmbientLight(0xffffff, 2.0); // Bright Ghibli sun
        this.scene.add(ambientLight);

        const sunLight = new THREE.DirectionalLight(0xf8f1cc, 1.2);
        sunLight.position.set(5, 10, 5);
        this.scene.add(sunLight);
    }

    async loadData() {
        try {
            const response = await fetch('data.json');
            this.data = await response.json();
            
            // Add mock data if extraction is too sparse for visual testing
            if (this.data.length < 5) {
                const names = ["Sophie", "Howl", "Chihiro", "Haku", "Kiki", "Satsuki", "Mei"];
                for (let i = this.data.length; i < 8; i++) {
                    this.data.push({
                        name: names[i % names.length],
                        programme: "EXPLORER",
                        cgpa: 9.8 - (i * 0.2)
                    });
                }
            }
            
            document.getElementById('total-students').textContent = this.data.length;
        } catch (e) {
            console.error(e);
        }
    }

    renderLeaderboard() {
        const listContainer = document.getElementById('rank-items');
        listContainer.innerHTML = '';

        // Sort by CGPA descending
        this.data.sort((a, b) => b.cgpa - a.cgpa);

        this.data.forEach((item, index) => {
            const el = document.createElement('div');
            el.className = `rank-item fade-in`;
            el.style.animationDelay = `${index * 0.1}s`;
            el.innerHTML = `
                <span class="rank-number">#${index + 1}</span>
                <div class="student-info">
                    <span class="name">${item.name}</span>
                    <span class="programme">${item.programme}</span>
                </div>
                <span class="score">${item.cgpa.toFixed(2)}</span>
            `;
            
            // Add click listener for detailed view
            el.addEventListener('click', () => this.showModal(item, index + 1));
            
            listContainer.appendChild(el);
        });

        this.setupModalControls();
    }

    setupModalControls() {
        const overlay = document.getElementById('modal-overlay');
        const closeBtn = overlay.querySelector('.close-btn');
        
        closeBtn.onclick = () => overlay.classList.remove('active');
        overlay.onclick = (e) => {
            if (e.target === overlay) overlay.classList.remove('active');
        };
    }

    showModal(student, rank) {
        const overlay = document.getElementById('modal-overlay');
        
        // Populate modal data
        document.querySelector('.modal-rank').textContent = `#${rank}`;
        document.getElementById('modal-name').textContent = student.name;
        document.getElementById('modal-prog').textContent = student.programme;
        document.getElementById('modal-score').textContent = student.cgpa.toFixed(2);
        
        const detailsBody = document.getElementById('details-body');
        detailsBody.innerHTML = '';
        
        if (student.details && student.details.length > 0) {
            student.details.forEach(detail => {
                const tr = document.createElement('tr');
                const statusClass = detail.status === 'COMPLETED' ? 'status-completed' : 'status-pending';
                tr.innerHTML = `
                    <td>${detail.course}</td>
                    <td>${detail.marks}</td>
                    <td class="${statusClass}">${detail.status}</td>
                `;
                detailsBody.appendChild(tr);
            });
        } else {
            detailsBody.innerHTML = '<tr><td colspan="3" style="text-align:center">No detailed records found</td></tr>';
        }

        overlay.classList.add('active');
    }

    async createLayers() {
        const loader = new THREE.TextureLoader();
        
        // Dynamic scaling to cover full screen (similar to CSS background-size: cover)

        // LAYER 1: STATIC BACKGROUND (Meadow/Cottage)
        const bgTexture = await loader.loadAsync('assets/meadow.png');
        this.bgAspect = bgTexture.image.width / bgTexture.image.height;
        
        const bgMaterial = new THREE.MeshBasicMaterial({ map: bgTexture });
        this.bgPlane = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), bgMaterial);
        this.bgPlane.position.set(0, 0, -10);
        this.scene.add(this.bgPlane);
        
        // Initial scale
        this.updateBackgroundScale();

        // LAYER 2: ANIMATED TREE (with White Keying Shader)
        const treeTexture = await loader.loadAsync('assets/tree_layer.png');
        const treeAspect = treeTexture.image.width / treeTexture.image.height;
        const treeHeight = 28;
        const treeWidth = treeHeight * treeAspect;

        // Shader to key out the white background
        const treeMaterial = new THREE.ShaderMaterial({
            uniforms: { uTexture: { value: treeTexture } },
            vertexShader: `
                varying vec2 vUv;
                void main() {
                    vUv = uv;
                    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
                }
            `,
            fragmentShader: `
                uniform sampler2D uTexture;
                varying vec2 vUv;
                void main() {
                    vec4 color = texture2D(uTexture, vUv);
                    // Key out off-white colors (threshold 0.99 for pure white)
                    if (color.r > 0.99 && color.g > 0.99 && color.b > 0.99) discard;
                    gl_FragColor = color;
                }
            `,
            transparent: true
        });
        
        this.treeLayer = new THREE.Mesh(new THREE.PlaneGeometry(treeWidth, treeHeight), treeMaterial);
        this.treeLayer.position.set(-2, 0, 0); // SLIGHT LEFT SHIFT FOR BALANCE
        this.scene.add(this.treeLayer);
        
        this.treeBox = new THREE.Box3().setFromObject(this.treeLayer);
    }

    async loadCharacters() {
        const loader = new THREE.TextureLoader();
        const atlas = await loader.loadAsync('assets/character_atlas.png');
        atlas.colorSpace = THREE.SRGBColorSpace;

        // Custom Shader Material with Hue shift for uniqueness
        const charMaterialBase = new THREE.ShaderMaterial({
            uniforms: { 
                uTexture: { value: atlas },
                uHueShift: { value: 0.0 }, // Subtle variety only
                uSaturation: { value: 1.0 },
                uOffset: { value: new THREE.Vector2(0, 0) },
                uRepeat: { value: new THREE.Vector2(1/8, 1/5) } // 8 cols, 5 rows
            },
            vertexShader: `
                varying vec2 vUv;
                uniform vec2 uOffset;
                uniform vec2 uRepeat;
                void main() {
                    vUv = uv * uRepeat + uOffset;
                    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
                }
            `,
            fragmentShader: `
                uniform sampler2D uTexture;
                uniform float uHueShift;
                uniform float uSaturation;
                varying vec2 vUv;

                vec3 hueShift(vec3 color, float shift) {
                    vec3 k = vec3(0.57735, 0.57735, 0.57735);
                    float cosAngle = cos(shift);
                    return color * cosAngle + cross(k, color) * sin(shift) + k * dot(k, color) * (1.0 - cosAngle);
                }

                void main() {
                    vec4 color = texture2D(uTexture, vUv);
                    if (color.r > 0.99 && color.g > 0.99 && color.b > 0.99) discard;
                    
                    vec3 shifted = hueShift(color.rgb, uHueShift);
                    // Simple saturation adjustment
                    float gray = dot(shifted, vec3(0.299, 0.587, 0.114));
                    shifted = mix(vec3(gray), shifted, uSaturation);
                    
                    gl_FragColor = vec4(shifted, color.a);
                }
            `,
            transparent: true
        });

        const displayData = this.data.slice(0, 40);

        displayData.forEach((student, i) => {
            // Unique sprite selection (Grid: 8 cols, 5 rows)
            let col = i % 8;
            let row = Math.floor(i / 8) % 5;
            
            // Physical Tree Anchors for Top 10
            const treeAnchors = [
                { x: -2.0, y: 11.5, behavior: 'cheering', pose: 'standing' },  // Peak
                { x: -4.8, y: 7.2,  behavior: 'resting',  pose: 'sitting' },   // High Left Branch
                { x:  1.0, y: 5.8,  behavior: 'cheering', pose: 'standing' },  // High Right Branch
                { x: -1.7, y: 3.8,  behavior: 'climbing', pose: 'climbing' },  // High Trunk
                { x: -5.8, y: 1.8,  behavior: 'resting',  pose: 'sitting' },   // Mid Left Branch
                { x:  1.8, y: 0.8,  behavior: 'resting',  pose: 'sitting' },   // Mid Right Branch
                { x: -2.2, y: -0.2, behavior: 'climbing', pose: 'climbing' },  // Mid Trunk
                { x: -4.5, y: -3.5, behavior: 'resting',  pose: 'resting' },   // Low Left Branch
                { x:  3.0, y: -4.0, behavior: 'cheering', pose: 'standing' },  // Low Right Branch
                { x: -2.0, y: -7.0, behavior: 'climbing', pose: 'climbing' }   // Low Trunk
            ];

            const isTop10 = i < treeAnchors.length;
            let targetX, targetY, behavior, zone;

            if (isTop10) {
                const anchor = treeAnchors[i];
                zone = 'tree';
                targetX = anchor.x;
                targetY = anchor.y;
                behavior = anchor.behavior;
                
                // Map atlas rows: Row 2=climbing, Row 3=sitting, Rows 0,1=standing
                if (anchor.pose === 'climbing') row = 2;
                else if (anchor.pose === 'sitting' || anchor.pose === 'resting') row = 3;
                else row = i % 2; 
            } else {
                zone = 'meadow';
                targetY = -12.5 - Math.random() * 2.5;
                targetX = (Math.random() - 0.5) * 30 - 2;
                behavior = Math.random() > 0.5 ? 'walking' : 'resting';
                row = Math.random() > 0.4 ? 4 : Math.floor(Math.random() * 2);
            }

            const mat = charMaterialBase.clone();
            mat.uniforms.uRepeat.value.set(1/8, 1/5);
            mat.uniforms.uOffset.value.set(col / 8, (4 - row) / 5);
            
            mat.uniforms.uHueShift.value = (Math.random() - 0.5) * 0.15;
            
            const mesh = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), mat);
            const scale = (zone === 'tree' ? 3.8 : 3.2) * (0.95 + Math.random() * 0.1);
            mesh.scale.set(scale, scale, 1);
            mesh.position.set(targetX, targetY, 2);
            
            
            this.scene.add(mesh);
            this.avatars.push(mesh);

            // --- NAME TAG ---
            const label = this.createLabel(student.name);
            label.position.set(targetX, targetY + 2.2, 5); 
            this.scene.add(label);

            mesh.userData = {
                phase: Math.random() * Math.PI * 2,
                baseY: targetY,
                baseX: targetX,
                behavior: behavior,
                zone: zone,
                label: label,
                speed: 0.3 + Math.random() * 0.4,
                walkDir: Math.random() > 0.5 ? 1 : -1
            };
        });

        this.initLeaves();
    }

    createLabel(text) {
        const canvas = document.createElement('canvas');
        const ctx = canvas.getContext('2d');
        canvas.width = 512;
        canvas.height = 128;
        
        ctx.fillStyle = 'rgba(255, 255, 255, 0.8)';
        ctx.roundRect(100, 30, 312, 60, 30);
        ctx.fill();
        
        ctx.font = 'bold 36px Fredoka';
        ctx.fillStyle = '#2c3e50';
        ctx.textAlign = 'center';
        ctx.fillText(text.length > 15 ? text.substring(0, 15) + '...' : text, 256, 72);
        
        const texture = new THREE.CanvasTexture(canvas);
        const mat = new THREE.SpriteMaterial({ map: texture, transparent: true });
        const sprite = new THREE.Sprite(mat);
        sprite.scale.set(4, 1, 1);
        return sprite;
    }

    getRankColor(index) {
        const colors = [0xff5722, 0xffeb3b, 0x8bc34a, 0x03a9f4, 0x9c27b0];
        return colors[index % colors.length];
    }

    addTool(parent, rank) {
        if (rank === 0) {
            // Gold Banner/Tool
        }
    }

    initLeaves() {
        const leafGeo = new THREE.PlaneGeometry(0.15, 0.25);
        const leafMat = new THREE.MeshBasicMaterial({ color: 0x4caf50, side: THREE.DoubleSide });

        for (let i = 0; i < 40; i++) {
            const leaf = new THREE.Mesh(leafGeo, leafMat);
            this.resetLeaf(leaf);
            this.scene.add(leaf);
            this.leaves.push(leaf);
        }
    }

    resetLeaf(leaf) {
        leaf.position.set(
            (Math.random() - 0.5) * 20,
            12 + Math.random() * 5,
            1
        );
        leaf.userData = {
            vX: (Math.random() - 0.5) * 0.05,
            vY: -0.02 - Math.random() * 0.05,
            vR: (Math.random() - 0.5) * 0.1
        };
    }

    updateCamera() {
        const aspect = window.innerWidth / window.innerHeight;
        // On portrait screens, we need a larger d to keep the tree vertically centered but fully visible
        const d = aspect < 1 ? 22 / aspect : 15;
        
        if (!this.camera) {
            this.camera = new THREE.OrthographicCamera(-15 * aspect, 15 * aspect, 15, -15, 1, 1000);
            this.camera.position.set(0, 0, 50);
            this.camera.lookAt(0, 0, 0);
        }

        const size = aspect < 1 ? 18 : 15; // Vertical scale factor
        this.camera.left = -size * aspect;
        this.camera.right = size * aspect;
        this.camera.top = size;
        this.camera.bottom = -size;
        this.camera.updateProjectionMatrix();

        this.updateBackgroundScale();
    }

    updateBackgroundScale() {
        if (!this.bgPlane || !this.bgAspect) return;
        
        const aspect = window.innerWidth / window.innerHeight;
        const viewHeight = this.camera.top * 2;
        
        let width, height;
        if (aspect > this.bgAspect) {
            width = viewHeight * aspect;
            height = width / this.bgAspect;
        } else {
            height = viewHeight;
            width = height * this.bgAspect;
        }

        // Stretch slightly to ensure no gaps
        this.bgPlane.scale.set(width * 1.05, height * 1.05, 1);
    }

    handleResize() {
        window.addEventListener('resize', () => {
            this.renderer.setSize(window.innerWidth, window.innerHeight);
            this.updateCamera();
        });
    }

    animate() {
        requestAnimationFrame(() => this.animate());
        const time = this.clock.getElapsedTime();
        const delta = this.clock.getDelta();

        // 1. Natural Wind Sway (Tree)
        if (this.treeLayer) {
            this.treeLayer.rotation.z = Math.sin(time * 0.5) * 0.01;
            this.treeLayer.scale.y = 1 + Math.sin(time * 0.8) * 0.005;
        }

        // 2. Falling Leaves
        this.leaves.forEach(leaf => {
            leaf.position.x += leaf.userData.vX + Math.sin(time + leaf.position.y) * 0.02;
            leaf.position.y += leaf.userData.vY;
            leaf.rotation.z += leaf.userData.vR;
            if (leaf.position.y < -15) this.resetLeaf(leaf);
        });

        // 3. Avatars (Physics-Linked Behaviors)
        this.avatars.forEach(sprite => {
            if (sprite.userData && sprite.userData.phase !== undefined) {
                const ud = sprite.userData;
                const p = ud.phase;

                if (ud.zone === 'tree') {
                    // Tree Physics: Sway with the tree
                    const treeSway = Math.sin(time * 0.5) * 0.01;
                    const treeScale = 1 + Math.sin(time * 0.8) * 0.005;
                    
                    // Pivot position based on tree rotation (rough approximation for 2D planes)
                    const pivotY = 0; // Tree center
                    const relativeY = ud.baseY - pivotY;
                    
                    if (ud.behavior === 'cheering') {
                        sprite.position.y = ud.baseY + Math.abs(Math.sin(time * 3 + p)) * 0.5;
                        sprite.rotation.z = treeSway + Math.sin(time * 5 + p) * 0.1;
                    } else {
                        sprite.position.y = ud.baseY + Math.sin(time * ud.speed + p) * 0.2;
                        sprite.rotation.z = treeSway;
                    }
                    
                    // Apply tree-relative X shift
                    sprite.position.x = ud.baseX + (relativeY * Math.sin(treeSway));
                } else {
                    // Meadow Zone Physics: Walking or Idling
                    if (ud.behavior === 'walking') {
                        ud.baseX += ud.walkDir * 0.01 * ud.speed;
                        if (Math.abs(ud.baseX - (-2)) > 15) ud.walkDir *= -1; // Boundary check
                        
                        sprite.position.x = ud.baseX;
                        sprite.position.y = ud.baseY + Math.abs(Math.sin(time * 5)) * 0.2; // Little hop walk
                        sprite.rotation.z = Math.sin(time * 10) * 0.05;
                    } else {
                        // Resting/Looking up
                        sprite.position.y = ud.baseY + Math.sin(time * 0.5 + p) * 0.05;
                        sprite.rotation.z = 0;
                    }
                }

                // Update label position
                if (ud.label) {
                    ud.label.position.x = sprite.position.x;
                    ud.label.position.y = sprite.position.y + 2.2;
                    // Wind sway for labels too if on tree
                    if (ud.zone === 'tree') {
                        ud.label.position.x += Math.sin(time * 0.5) * 0.02;
                    }
                }
            }
        });

        this.renderer.render(this.scene, this.camera);
    }
}

new GhibliWorld();
