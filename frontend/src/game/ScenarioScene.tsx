import { useFrame, type ThreeEvent } from '@react-three/fiber';
import { createContext, memo, useContext, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import {
  BoxGeometry, ExtrudeGeometry, Shape, BufferGeometry, CylinderGeometry, ConeGeometry, DoubleSide, Float32BufferAttribute,
  IcosahedronGeometry, LatheGeometry, MeshStandardMaterial, MeshBasicMaterial, SphereGeometry, Vector2, Object3D,
  type InstancedMesh,
  type Group, type OrthographicCamera,
} from 'three';
import { cameraLookAt, cameraOffset, cameraZoom, followTarget } from './camera';
import { VisualOccluder } from './VisualOccluder';
import { primaryAction } from './input';
import { SCENARIO, type Region } from './local/scenario';
import type { Action, EntityId, LocalState, Vec3 } from './local/types';

const { palette, rules } = SCENARIO;
const noRaycast = () => {};

function FollowCamera({ position, reducedMotion }: { position: Vec3; reducedMotion: React.RefObject<boolean> }) {
  const target = useRef(position);

  useFrame(({ camera, size }, delta) => {
    const view = camera as OrthographicCamera;
    const { width, height } = size;
    if (width > 0 && height > 0 && (view.right !== width / 2 || view.top !== height / 2)) {
      view.left = -width / 2;
      view.right = width / 2;
      view.top = height / 2;
      view.bottom = -height / 2;
      view.zoom = cameraZoom(width, height);
      view.updateProjectionMatrix();
    }
    target.current = followTarget(target.current, position, delta, reducedMotion.current);
    const [x, y, z] = cameraLookAt(target.current);
    view.position.set(x + cameraOffset[0], y + cameraOffset[1], z + cameraOffset[2]);
    view.lookAt(x, y, z);
  });

  return null;
}

function makeArt() {
  const outline = new Shape();
  outline.moveTo(-.46, -.46); outline.lineTo(.46, -.46);
  outline.lineTo(.46, .46); outline.lineTo(-.46, .46); outline.closePath();
  const stoneBlock = new ExtrudeGeometry(outline, {
    depth: .92, bevelEnabled: true, bevelSize: .04, bevelThickness: .04, bevelSegments: 1, steps: 1,
  });
  stoneBlock.center();
  const wing = new BufferGeometry();
  wing.setAttribute('position', new Float32BufferAttribute([
    0, 0, 0, .56, .85, -.05, .83, .32, .57,
    0, 0, 0, .83, .32, .57, .46, .34, .44,
    0, 0, 0, .46, .34, .44, .48, .1, .68,
  ], 3));
  wing.computeVertexNormals();

  const matte = (color: string, roughness = .85) => new MeshStandardMaterial({ color, roughness, flatShading: true });
  return {
    geometry: {
      block: stoneBlock, hitbox: new BoxGeometry(), ball: new SphereGeometry(.5, 10, 6),
      rock: new IcosahedronGeometry(.5, 2), cone: new ConeGeometry(.5, 1, 7),
      post: new CylinderGeometry(.5, .5, 1, 10), cloak: new CylinderGeometry(.23, .5, 1, 9),
      coin: new CylinderGeometry(.5, .5, 1, 22), wing,
      bell: new LatheGeometry([
        [0, .29], [.12, .26], [.17, .17], [.19, -.05], [.245, -.16],
        [.325, -.21], [.325, -.25], [.27, -.25], [.14, .13], [0, .14],
      ].map(([x, y]) => new Vector2(x, y)), 18),
    },
    material: {
      stone: matte(palette.stone), chalk: matte(palette.lightStone), sandstone: matte('#AC9B7C'),
      grout: matte('#625F4D'), cliff: matte('#575F53'), shale: matte('#6C7365'),
      moss: matte(palette.moss), leaf: matte(palette.foliage), leafTip: matte('#75945A'),
      water: matte('#377A7A', .4), ripple: matte('#A5CFC1', .6),
      distantRock: matte('#7C9990'), farRock: matte('#9AB5A5'),
      canopy: matte('#3E7158'), canopyLight: matte('#77934E'), canopyGold: matte('#ADB66C'),
      bark: matte('#685E46'), vine: matte('#426C46'),
      mist: new MeshBasicMaterial({color:'#ADC8BB',transparent:true,opacity:.17,depthWrite:false}),
      wood: matte(palette.bridge), leather: matte('#794C32'), leatherTrim: matte('#AB7546'),
      hood: matte(palette.cloak, .9), lining: matte('#354C66', .9),
      face: matte('#D4A781'), dark: matte('#252524'),
      dragon: matte(palette.dragon), dragonShade: matte('#874039'),
      horn: matte('#E2C08D'), membrane: new MeshStandardMaterial({ color: '#D38665', side: DoubleSide, roughness: .85 }),
      iron: new MeshStandardMaterial({ color: '#495452', roughness: .45, metalness: .45 }),
      gold: new MeshStandardMaterial({ color: palette.seal, roughness: .45, metalness: .65 }),
      goldShade: matte(palette.bronze, .55), bridge: matte('#987254'),
    },
  };
}

type Art = ReturnType<typeof makeArt>;
type Material = keyof Art['material'];
const ArtContext = createContext<Art | null>(null);

function Part({ shape = 'block', tint, at, size, turn, shadow = true }: {
  shape?: keyof Art['geometry'];
  tint: Material;
  at: Vec3;
  size: Vec3;
  turn?: Vec3;
  shadow?: boolean;
}) {
  const art = useContext(ArtContext)!;
  return <mesh geometry={art.geometry[shape]} material={art.material[tint]}
    position={at} scale={size} rotation={turn} castShadow={shadow} receiveShadow raycast={noRaycast} />;
}

function Surface({ region, onClick }: { region: Region; onClick: (event: ThreeEvent<MouseEvent>) => void }) {
  const { id, x, z, gradeZ, heightAtZ0, requiresBridge } = region;
  const width = x[1] - x[0];
  const depth = z[1] - z[0];
  const centerX = (x[0] + x[1]) / 2;
  const centerZ = (z[0] + z[1]) / 2;
  const middleY = heightAtZ0 + gradeZ * depth / 2;
  const slope = Math.atan(gradeZ);
  const stairs = id === 'main_stairs';
  const columns = requiresBridge ? 6 : Math.ceil(width / 1.12);
  const rows = requiresBridge ? 1 : stairs ? rules.stairRisers : Math.ceil(depth / 1.05);
  const tileX = width / columns;
  const tileZ = depth / rows;
  const stone: Material[] = ['chalk', 'stone', 'sandstone', 'chalk', 'stone'];

  return <group name={id}>
    <mesh position={[centerX, middleY, centerZ]} rotation={[-Math.PI / 2 - slope, 0, 0]} onClick={onClick}>
      <planeGeometry args={[width, depth * Math.hypot(1, gradeZ)]} />
      <meshBasicMaterial visible={false} />
    </mesh>
    <Part tint={requiresBridge ? 'wood' : 'grout'} at={[centerX, middleY - .11, centerZ]}
      size={[width, .22, depth * Math.hypot(1, gradeZ)]} turn={[-slope, 0, 0]} />
    {requiresBridge && [z[0] - .1, z[1] + .1].map(railZ => <group key={railZ}>
      <Part tint="wood" at={[centerX, middleY + .68, railZ]} size={[width, .12, .14]} />
      <Part tint="wood" at={[centerX, middleY - .24, railZ]} size={[width, .25, .17]} />
      {[x[0] + .14, centerX, x[1] - .14].map(postX => <Part key={postX} tint="wood"
        at={[postX, middleY + .2, railZ]} size={[.18, .96, .16]} />)}
    </group>)}
    {Array.from({ length: columns * rows }, (_, index) => {
      const column = index % columns;
      const row = Math.floor(index / columns);
      const distance = (row + .5) * tileZ;
      const thickness = stairs ? .3 : .09;
      return <Part key={index} tint={requiresBridge ? 'bridge' : stone[(column * 7 + row * 3 + column * row) % stone.length]}
        at={[x[0] + (column + .5) * tileX, heightAtZ0 + gradeZ * distance - thickness / 2 + .012, z[0] + distance]}
        size={[tileX - .025, thickness, tileZ * (stairs ? 1 : Math.hypot(1, gradeZ)) - .027]}
        turn={stairs ? undefined : [-slope, 0, 0]} shadow={false} />;
    })}
  </group>;
}

function Arch({ at, span, height = 1.72, turn = 0 }: {
  at: Vec3; span: number; height?: number; turn?: number;
}) {
  const radius = span / 2 + .15;
  return <group position={at} rotation={[0, turn, 0]}>
    {[-1, 1].map(side => <group key={side} position={[side * radius, 0, 0]}>
      <Part tint="sandstone" at={[0, .13, 0]} size={[.42, .26, .58]} />
      {[0, 1, 2, 3].map(i => <Part key={i} tint={i % 2 ? 'stone' : 'chalk'}
        at={[0, (i + .5) * height / 4, 0]} size={[.33, height / 4 - .01, .46]} />)}
      <Part tint="chalk" at={[0, height, 0]} size={[.44, .17, .54]} />
    </group>)}
    {Array.from({ length: 11 }, (_, i) => {
      const angle = Math.PI * (i + .5) / 11;
      return <Part key={i} tint={i === 5 ? 'chalk' : i % 2 ? 'sandstone' : 'stone'}
        at={[Math.cos(angle) * radius, height + Math.sin(angle) * radius, 0]}
        size={[.37, radius * .29, .49]} turn={[0, 0, angle]} />;
    })}
  </group>;
}

function Fern({ at, size, turn = 0 }: { at: Vec3; size: number; turn?: number }) {
  return <group position={at} scale={size} rotation={[0, turn, 0]}>
    <Part shape="rock" tint="moss" at={[0, .03, 0]} size={[.95, .2, .9]} />
    {[0, 1.2, 2.5, 3.8, 5.1].map((angle, i) => <group key={angle} rotation={[0, angle, 0]}>
      <Part shape="ball" tint={i % 2 ? 'leaf' : 'leafTip'} at={[.22, .26, 0]}
        size={[.66, .135, .24]} turn={[0, 0, .54]} />
      <Part shape="ball" tint="leaf" at={[.15, .14, .12]} size={[.36, .1, .16]} turn={[0, -.6, .27]} />
    </group>)}
  </group>;
}

const Ruin = memo(function Ruin({ player, reducedMotion }: { player: Vec3; reducedMotion: React.RefObject<boolean> }) {
  return <group name="ruin-perimeter">
    {SCENARIO.regions.filter(({ requiresBridge }) => !requiresBridge).map(({ id, x, z, heightAtZ0, gradeZ }) => {
      const width = x[1] - x[0];
      const depth = z[1] - z[0];
      const tiers = gradeZ ? rules.stairRisers : 1;
      const segment = depth / tiers;
      return <group key={id}>
        {Array.from({ length: tiers }, (_, i) => {
          const top = heightAtZ0 + gradeZ * i * segment - .19;
          return <Part key={i} tint="cliff" at={[(x[0] + x[1]) / 2, (top - 3.4) / 2, z[0] + (i + .5) * segment]}
            size={[width - .06, top + 3.4, segment]} />;
        })}
        {Array.from({ length: Math.ceil(depth) }, (_, i) => <Part key={i} shape="rock" tint={i % 2 ? 'cliff' : 'shale'}
          at={[x[1] - .26, heightAtZ0 + gradeZ * (i + .5) - 1.91, z[0] + i + .45]}
          size={[1.25, 3.1 + (i % 3) * .22, 1.35]} turn={[.1, i * .56, .15]} />)}
        {Array.from({ length: Math.ceil(width) }, (_, i) => <Part key={i} shape="rock" tint={i % 2 ? 'shale' : 'cliff'}
          at={[x[0] + i + .5, heightAtZ0 + gradeZ * depth - 1.96, z[1] - .25]}
          size={[1.43, 3.18, 1.24]} turn={[.15, i * .61, -.12]} />)}
      </group>;
    })}
    <VisualOccluder player={player} reducedMotion={reducedMotion}><Arch at={[1.5, 0, 6]} span={3.14} height={1.1} /></VisualOccluder>
    <VisualOccluder player={player} reducedMotion={reducedMotion}><Arch at={[11.5, 2, 9.65]} span={2.64} height={2.3} /></VisualOccluder>
    {[8.45, 9.05, 13.08].map((x,i) => <group key={x}>
      {[0,1,2,3,4].map(row => <Part key={row} tint={row%2?'stone':'sandstone'}
        at={[x,2.3+row*.56,9.6]} size={[.57,.54,.52]} />)}
      <Fern at={[x,4.9,9.6]} size={.7+i*.1} />
    </group>)}
    <VisualOccluder player={player} reducedMotion={reducedMotion}><Arch at={[6.1, 2, 15.43]} span={2.64} /></VisualOccluder>
    <VisualOccluder player={player} reducedMotion={reducedMotion}><Arch at={[11.5, 2, 15.43]} span={2.64} /></VisualOccluder>
    <VisualOccluder player={player} reducedMotion={reducedMotion}><Arch at={[18.1, 2, 15.43]} span={2.66} /></VisualOccluder>
    <VisualOccluder player={player} reducedMotion={reducedMotion}><Arch at={[20.43, 2, 11.65]} span={2.15} turn={Math.PI / 2} /></VisualOccluder>
    {[4.63, 12.97, 16.62].map(x => <group key={x} position={[x, 3.05, 15.7]}>
      <Part shape="post" tint="goldShade" at={[0, .43, .008]} size={[.065, .59, .065]} turn={[0, 0, Math.PI / 2]} />
      <Part tint="lining" at={[0, .1, .035]} size={[.46, .64, .045]} />
      <Part shape="cone" tint="lining" at={[0, -.318, .035]} size={[.47, .22, .045]} turn={[0, 0, Math.PI]} />
      <Part tint="gold" at={[0, .13, .068]} size={[.16, .16, .019]} turn={[0, 0, Math.PI / 4]} />
    </group>)}
    {Array.from({ length: 8 }, (_, i) => <group key={i}>
      <Part tint={i % 2 ? 'chalk' : 'stone'} at={[4.73, .12 + i * .25, 6.25 + i * .5]} size={[.45, .35, .48]} />
      <Part tint={i % 2 ? 'stone' : 'chalk'} at={[8.27, .13 + i * .25, 6.25 + i * .5]} size={[.45, .4, .48]} />
    </group>)}
    {[.85, 1.75, 3.72, 5.23].map((z, i) => <group key={z}>
      <Part tint="stone" at={[9.32, -.09, z]} size={[.57, .42, .82]} />
      <Part tint="sandstone" at={[9.3, .155, z]} size={[.57, .12, .77]} turn={[0, i * .042, .05]} />
    </group>)}
    {([[.29, .8], [.33, 3.1], [.41, 5.34], [8.68, 3.7], [4.83, 14.68], [8.71, 14.7], [11.8, 14.7]] as const).map(([x, z], i) =>
      <Part key={i} shape="rock" tint={i % 2 ? 'leafTip' : 'moss'} at={[x, z > 10 ? 2.02 : .02, z]}
        size={[.46 + i % 3 * .11, .021, .37]} turn={[0, i * 1.3, 0]} shadow={false} />)}
    <Part tint="water" at={[3.62, -.35, 7.7]} size={[1.16, .07, 4.7]} turn={[-.44, 0, 0]} />
    <Part tint="water" at={[-.63, -.48, 3.8]} size={[1.2, .08, 4.8]} />
    <Part tint="water" at={[-.63, -1.46, 6.24]} size={[.83, 2.05, .1]} />
    {[0, 1, 2, 3, 4].map(i => <Part key={i} tint="ripple" at={[-.58 + (i % 3) * .26, -.43, 2 + i * .79]}
      size={[.08, .018, .45]} />)}
    {([
      [-.42, 0, 1.1], [-.29, 0, 4.9], [3.3, .08, 6.4], [4.37, .9, 7.95],
      [3.45, 1.52, 9.4], [8.48, 1.34, 8.65], [8.74, .01, 5.95],
      [12.13, 2, 15.29], [10.09, 2, 15.28], [7.62, 2, 15.25], [4.52, 2, 15.21],
      [12.7, 2, 14.94], [19.65, 2, 14.93], [20.19, 2, 10.2],
    ] satisfies Vec3[]).map((at, i) => <Fern key={i} at={at} size={.54 + (i % 4) * .13} turn={i * 2.1} />)}
    {Array.from({ length: 6 }, (_, i) => <Part key={i} shape="rock" tint={i % 2 ? 'cliff' : 'shale'}
      at={[-5.8 + i * 6.1, -9 - (i % 3), 21.5 + i % 2 * 4]}
      size={[5.1, 8 + i % 3 * 2, 5.8]} turn={[.18, i, .1]} shadow={false} />)}
  </group>;
});

// Scenery is visual only: it must never add navigation or intercept ground clicks.
function LandscapeBatch({ shape, tint, parts }: {
  shape: keyof Art['geometry']; tint: Material;
  parts: { at: Vec3; size: Vec3; turn: Vec3 }[];
}) {
  const art = useContext(ArtContext)!;
  const mesh = useRef<InstancedMesh>(null);
  useLayoutEffect(() => {
    const transform = new Object3D();
    parts.forEach(({ at, size, turn }, i) => {
      transform.position.set(...at);
      transform.scale.set(...size);
      transform.rotation.set(...turn);
      transform.updateMatrix();
      mesh.current!.setMatrixAt(i, transform.matrix);
    });
    mesh.current!.instanceMatrix.needsUpdate = true;
    mesh.current!.computeBoundingSphere();
  }, [parts]);
  return <instancedMesh ref={mesh} args={[art.geometry[shape], art.material[tint], parts.length]}
    raycast={noRaycast} receiveShadow />;
}

function makeLandscape() {
  const batches = new Map<string, { shape: keyof Art['geometry']; tint: Material;
    parts: { at: Vec3; size: Vec3; turn: Vec3 }[] }>();
  function add(shape: keyof Art['geometry'], tint: Material, at: Vec3, size: Vec3, turn: Vec3 = [0, 0, 0]) {
    const key = `${shape}:${tint}`;
    if (!batches.has(key)) batches.set(key, { shape, tint, parts: [] });
    batches.get(key)!.parts.push({ at, size, turn });
  }
  // A visible riverbed and continuous cliff roots anchor the playable plateau.
  add('block', 'water', [7, -12, 6], [160, .3, 160]);
  SCENARIO.regions.filter(r => !r.requiresBridge).forEach(({x, z}, i) => {
    add('rock', 'cliff', [(x[0]+x[1])/2, -9.2, (z[0]+z[1])/2],
      [x[1]-x[0]+2, 12, z[1]-z[0]+2], [0, i*.2, 0]);
  });
  function tree(x: number, y: number, z: number, scale: number, seed: number) {
    add('rock','shale',[x,(y-14)/2,z],[3.4*scale,y+14,3.4*scale],[0,seed,0]);
    add('rock','moss',[x,y-.05,z],[2.4*scale,.3*scale,2.3*scale],[0,seed,0]);
    add('post', 'bark', [x, y+scale*1.3, z], [.23*scale, 2.6*scale, .28*scale], [.07,seed,.13]);
    for (let j=0;j<3;j++) {
      const a=j*2.1+seed;
      add('post', 'bark', [x+Math.cos(a)*scale*.4,y+scale*2.2,z+Math.sin(a)*scale*.4],
        [.14*scale,1.5*scale,.16*scale], [Math.sin(a)*.7,0,Math.cos(a)*.7]);
    }
    for (let j=0;j<9;j++) {
      const a=j*2.4+seed, r=(j%3)*.45*scale;
      add('rock', j%3===0?'canopyGold':j%2?'canopy':'canopyLight',
        [x+Math.cos(a)*r, y+scale*(2.8+j%3*.22), z+Math.sin(a)*r],
        [scale*(1.5+j%2*.3),scale*.9,scale*1.5], [0,a,.15]);
    }
  }
  // Separate silhouettes and palette bands make depth readable without a flat sky card.
  for (let i = 0; i < 13; i++) {
    const x = -28 + i * 5, z = -18 - i%3*3;
    const top=1+i%4*1.3;
    add('rock', i%2 ? 'distantRock' : 'farRock', [x, -8, z], [9, 18+i%4*2.6, 12], [0,i*.61,.05]);
    add('rock', 'moss', [x,top-.15,z], [6,.5,7], [0,i,0]);
    tree(x,top,z,1.5+i%3*.25,i);
    const zz=-20+i*5;
    add('rock', i%2 ? 'farRock' : 'distantRock', [-20-i%3*2, -8, zz], [12, 18+i%3*3, 10], [.04,i*.7,0]);
    tree(-20-i%3*2,1+i%3*1.5,zz,1.3+i%2*.4,i+2);
  }
  // Ancient outlying pillars establish that this is one ruin within a larger valley.
  for (let i=0;i<7;i++) {
    const x=-14+i*4.1, z=-10-i%2*3, h=2+i%3;
    add('rock','distantRock',[x,-6,z],[4,12,5]);
    add('block','stone',[x,h/2,z],[.7,h,.7]);
    add('block','chalk',[x,h+.12,z],[1,.24,1]);
    add('rock','moss',[x,.05,z],[3,.25,3]);
  }
  // Canopies frame the courtyard from beyond its traversable boundary.
  tree(-1.7,-.4,-1,1.45,1);
  tree(10.7,-.7,-1.8,1.7,3);
  tree(-1.8,.8,10.5,1.35,5);
  tree(13.7,1.6,8.4,1.1,8);
  // Broken boundary masonry, stepped caps and creeping vegetation.
  for (let i=0;i<12;i++) {
    const x=i*.78-.1, h=.35+(i%4)*.17;
    add('block',i%2?'stone':'sandstone',[x,h/2,-.32],[.74,h,.52],[0,0,(i%3-1)*.035]);
    add('block','chalk',[x,h+.06,-.32],[.8,.12,.59]);
    add('rock','moss',[x,.02,-.05],[.63,.035,.36],[0,i,0]);
  }
  for (let i=0;i<8;i++) {
    const z=.4+i*.7;
    add('block','stone',[-.32,.26,z],[.5,.52,.65]);
  }
  // Hanging ivy lives on outer faces, never on an approach or walkable surface.
  const vines: Vec3[] = [[-.38,0,1.8],[-.38,0,4.6],[9.35,0,1],[9.35,0,3.4],
    [4.4,2,15.5],[7.8,2,15.5],[12.7,2,15.5],[20.35,2,12],[18.5,2,15.5]];
  vines.forEach(([x,y,z],i)=>{
    for(let j=0;j<18;j++) {
      const a=j*2.4+i, drop=j/18*(1.5+i%3*.5);
      add('ball',j%3?'vine':'leafTip',[x+Math.sin(a)*.22,y+.2-drop,z+Math.cos(a)*.18],
        [.34,.07,.22],[.3,a,.4]);
    }
    for(let j=0;j<5;j++) add('rock',j%2?'leaf':'moss',
      [x+Math.sin(j*2)*.3,y+.14,z+Math.cos(j*2)*.3],[.7,.28,.65],[0,j,0]);
  });
  // Small edge plants and fallen stone break the clean blockout's uniform surface.
  SCENARIO.regions.filter(r=>!r.requiresBridge && !r.gradeZ).forEach(({x,z,heightAtZ0})=>{
    for(let i=0;i<12;i++) {
      const xx=x[0]+.22+(x[1]-x[0]-.44)*(i/12), zz=z[1]-.13;
      for(let j=0;j<3;j++) add('cone', j%2?'leafTip':'moss',
        [xx+j*.055,heightAtZ0+.1,zz],[.09,.2+j*.04,.12],[.2,j,.3]);
      if(i%3===0) add('rock','moss',[xx,heightAtZ0+.016,zz-.18],[.35,.025,.5],[0,i,0]);
    }
    for(let i=0;i<8;i++) {
      const xx=x[0]+.4+(i*1.73)%(x[1]-x[0]-.8),zz=z[0]+.3+(i*2.37)%(z[1]-z[0]-.6);
      add('block','grout',[xx,heightAtZ0+.018,zz],[.018,.006,.12+i%3*.09],[0,i*.73,0]);
    }
  });
  // Stream cascades connect the gate's existing water channel to the river below.
  for(let i=0;i<5;i++) {
    add('block','water',[-.7+i*.16,-6.1,6.24],[.19,10.5,.12],[.015,0,.01]);
    add('block','ripple',[-.7+i*.16,-6.1,6.32],[.025,8.3-i*.6,.018]);
  }
  for(let i=0;i<6;i++) {
    add('block','water',[9.43,-5.7,3.7+i*.14],[.12,10.5,.17]);
    add('block','ripple',[9.51,-5.4,3.7+i*.14],[.018,7.8+i*.3,.024]);
  }
  add('rock','ripple',[9.45,-11.75,4.1],[2,.06,2.7]);
  for(let i=0;i<60;i++) {
    const x=-18+(i*7.3)%54,z=-12+(i*4.7)%49;
    add('ball',i%3?'water':'ripple',[x,-11.8,z],[1.3+i%4*.5,.025,.1],[0,-.2,0]);
  }
  add('block','mist',[7,-7,5],[150,.015,150]);
  add('block','mist',[7,-10,5],[150,.015,150]);
  return [...batches.entries()];
}

const Landscape = memo(function Landscape() {
  const batches = useMemo(makeLandscape, []);
  return <group name="ravine-environment">
    {batches.map(([key, batch]) => <LandscapeBatch key={key} {...batch} />)}
  </group>;
});

function Adventurer({ position, reducedMotion }: { position: Vec3; reducedMotion: React.RefObject<boolean> }) {
  const body = useRef<Group>(null);
  const previous = useRef(position);
  const left = useRef<Group>(null);
  const right = useRef<Group>(null);

  useFrame(({ clock }) => {
    const dx = position[0] - previous.current[0];
    const dz = position[2] - previous.current[2];
    const walking = Math.hypot(dx, dz) > .002 && Math.hypot(dx, dz) < .2;
    if (body.current && walking) body.current.rotation.y = Math.atan2(dx, dz);
    const stride = walking && !reducedMotion.current ? Math.sin(clock.elapsedTime * 15) * .46 : 0;
    if (left.current) left.current.rotation.x = stride;
    if (right.current) right.current.rotation.x = -stride;
    previous.current = position;
  });

  return <group name={rules.playerId} position={position}>
    <group ref={body} rotation={[0, -2.1, 0]}>
      {[-1, 1].map(side => <group key={side} ref={side < 0 ? left : right} position={[side * .13, .29, 0]}>
        <Part shape="post" tint="lining" at={[0, -.095, 0]} size={[.15, .19, .16]} />
        <Part shape="ball" tint="leather" at={[0, -.23, .046]} size={[.2, .145, .3]} />
      </group>)}
      <Part shape="cloak" tint="lining" at={[0, .47, -.018]} size={[.73, .49, .62]} />
      <Part shape="cloak" tint="hood" at={[0, .5, .01]} size={[.67, .49, .57]} />
      <Part shape="ball" tint="hood" at={[0, .754, -.04]} size={[.65, .21, .56]} />
      <Part shape="ball" tint="hood" at={[0, .988, -.025]} size={[.69, .57, .62]} />
      <Part shape="cone" tint="hood" at={[0, .98, -.35]} size={[.48, .55, .52]} turn={[-1.03, 0, 0]} />
      <Part shape="ball" tint="lining" at={[0, .966, .223]} size={[.49, .385, .15]} />
      <Part shape="ball" tint="face" at={[0, .935, .28]} size={[.36, .29, .13]} />
      {[-1, 1].map(side => <group key={side}>
        <Part shape="ball" tint="dark" at={[side * .069, .966, .342]} size={[.036, .045, .018]} />
        <Part shape="ball" tint="hood" at={[side * .279, .529, .036]} size={[.18, .35, .19]} turn={[0, 0, side * .23]} />
        <Part shape="ball" tint="face" at={[side * .32, .406, .074]} size={[.13, .135, .14]} />
      </group>)}
      <Part tint="leatherTrim" at={[.02, .57, -.251]} size={[.066, .34, .045]} turn={[0, 0, -.79]} />
      <Part tint="leather" at={[.155, .465, -.302]} size={[.31, .24, .15]} turn={[0, -.18, .19]} />
      <Part tint="leatherTrim" at={[.146, .548, -.37]} size={[.31, .104, .04]} turn={[0, -.18, .19]} />
      <Part tint="gold" at={[.156, .515, -.398]} size={[.055, .056, .018]} />
      <Part shape="ball" tint="gold" at={[0, .713, .275]} size={[.088, .088, .055]} />
    </group>
  </group>;
}

function Dragon({ mood, reducedMotion }: { mood: LocalState['dragon']; reducedMotion: React.RefObject<boolean> }) {
  const head = useRef<Group>(null);
  const wings = useRef<Group>(null);

  useFrame(({ clock }) => {
    if (!head.current || !wings.current) return;
    const idle = reducedMotion.current ? 0 : Math.sin(clock.elapsedTime * 1.45) * .028;
    head.current.position.y = (mood === 'alert' ? .71 : .48) + idle;
    head.current.rotation.y = mood === 'distracted' ? -.24 : mood === 'alert' ? .57 : .23;
    head.current.rotation.x = mood === 'alert' ? .18 : 0;
    wings.current.rotation.x = (mood === 'alert' ? .19 : -.03) + idle;
  });

  return <group rotation={[0, .45, 0]}>
    <Part shape="ball" tint="dragon" at={[0, .39, .16]} size={[1.19, .73, 1.39]} />
    <Part shape="ball" tint="dragonShade" at={[0, .255, -.27]} size={[.87, .45, .8]} />
    <Part shape="ball" tint="dragon" at={[.42, .24, .57]} size={[.56, .35, .47]} turn={[0, -.4, -.1]} />
    <Part shape="ball" tint="dragon" at={[.66, .155, .5]} size={[.49, .22, .32]} turn={[0, -.45, 0]} />
    <Part shape="cone" tint="dragonShade" at={[.807, .17, .37]} size={[.22, .38, .19]} turn={[-.86, 0, -.68]} />
    {[-1, 1].map(side => <group key={side}>
      <Part shape="ball" tint="dragon" at={[side * .39, .2, -.48]} size={[.45, .34, .59]} />
      <Part shape="ball" tint="dragonShade" at={[side * .45, .11, -.685]} size={[.34, .2, .39]} />
      <Part shape="ball" tint="dragon" at={[side * .43, .21, .27]} size={[.52, .42, .64]} />
      {[-.09, .045].map(offset => <Part key={offset} shape="cone" tint="horn"
        at={[side * .45 + offset, .11, -.86]} size={[.075, .15, .073]} turn={[-Math.PI / 2, 0, 0]} />)}
    </group>)}
    <group ref={wings}>
      {[-1, 1].map(side => <group key={side} position={[side * .16, .47, -.11]} scale={[side * .81, 1, 1]}>
        <Part shape="wing" tint="membrane" at={[0, 0, 0]} size={[1, 1, 1]} />
        <Part shape="ball" tint="dragon" at={[.28, .41, -.027]} size={[.11, 1.03, .12]} turn={[0, 0, -.59]} />
        <Part shape="ball" tint="dragon" at={[.697, .584, .26]} size={[.087, .83, .1]} turn={[.87, 0, .39]} />
        <Part shape="cone" tint="horn" at={[.56, .832, -.06]} size={[.095, .199, .085]} turn={[0, 0, -.52]} />
      </group>)}
    </group>
    <group ref={head} position={[0, .48, -.59]}>
      <Part shape="ball" tint="dragon" at={[0, .019, -.01]} size={[.64, .53, .65]} />
      <Part shape="ball" tint="dragonShade" at={[0, -.14, -.225]} size={[.52, .18, .47]} />
      <Part shape="ball" tint="dragon" at={[0, -.086, -.31]} size={[.52, .23, .46]} />
      {[-1, 1].map(side => <group key={side}>
        <Part shape="cone" tint="horn" at={[side * .207, .291, .077]} size={[.194, .43, .189]} turn={[.36, 0, -side * .3]} />
        <Part shape="cone" tint="dragonShade" at={[side * .3, .06, .071]} size={[.12, .25, .14]} turn={[.48, 0, -side]} />
        <Part shape="ball" tint="horn" at={[side * .247, .019, -.201]} size={[.155, .115, .104]} />
        <Part shape="ball" tint="dark" at={[side * .282, .017, -.222]} size={[.069, .094, .072]} />
        <Part shape="ball" tint="dark" at={[side * .117, -.02, -.489]} size={[.054, .038, .021]} />
      </group>)}
    </group>
  </group>;
}

function Bell() {
  return <>
    <Part tint="sandstone" at={[0, .11, 0]} size={[.92, .22, .91]} />
    {[-.33, .33].map(x => <group key={x} position={[x, 0, 0]}>
      <Part tint="wood" at={[0, .83, 0]} size={[.144, 1.52, .215]} />
      <Part tint="leather" at={[0, 1.35, 0]} size={[.185, .107, .256]} />
      <Part shape="post" tint="iron" at={[0, 1.351, .136]} size={[.07, .04, .07]} turn={[Math.PI / 2, 0, 0]} />
    </group>)}
    <Part tint="wood" at={[0, 1.54, 0]} size={[.98, .193, .23]} />
    <Part shape="post" tint="iron" at={[0, 1.402, 0]} size={[.078, .25, .078]} />
    <Part shape="bell" tint="gold" at={[0, 1.07, 0]} size={[.8, .82, .8]} />
    <Part shape="ball" tint="goldShade" at={[0, .826, 0]} size={[.12, .16, .12]} />
  </>;
}

function Seal({ owned }: { owned: boolean }) {
  return <>
    <Part tint="chalk" at={[0, .071, 0]} size={[.93, .142, .93]} />
    <Part tint="sandstone" at={[0, .24, 0]} size={[.71, .22, .71]} />
    <Part tint="chalk" at={[0, .384, 0]} size={[.87, .12, .87]} />
    <Part tint="goldShade" at={[.362, .24, 0]} size={[.015, .155, .155]} turn={[Math.PI / 4, 0, 0]} />
    {!owned && <group position={[0, .79, 0]} rotation={[0, .72, 0]}>
      <Part shape="coin" tint="gold" at={[0, 0, 0]} size={[.73, .122, .73]} turn={[Math.PI / 2, 0, 0]} />
      <Part shape="coin" tint="goldShade" at={[0, 0, .065]} size={[.61, .023, .61]} turn={[Math.PI / 2, 0, 0]} />
      <Part tint="gold" at={[0, -.119, .09]} size={[.34, .047, .029]} />
      {[-1, 0, 1].map(side => <Part key={side} shape="cone" tint="gold" at={[side * .116, .02, .09]}
        size={[.15, .247 - Math.abs(side) * .04, .049]} turn={[0, 0, -side * .38]} />)}
      <Part tint="gold" at={[0, -.032, .091]} size={[.31, .118, .031]} />
    </group>}
  </>;
}

function Gate({ open }: { open: boolean }) {
  return <>
    {[-1, 1].map(side => <group key={side} position={[side * 1.5, 0, .48]} rotation={[0, open ? Math.PI : 0, 0]}>
      {Array.from({ length: 5 }, (_, i) => {
        const offset = .14 + i * .28;
        const span = 1.5 - offset;
        const height = 1.06 + Math.sqrt(1.5 ** 2 - span ** 2) * .86;
        return <Part key={i} tint="iron" at={[-side * offset, height / 2, 0]} size={[.081, height, .102]} />;
      })}
      {[.27, .81, 1.35].map(y => <Part key={y} tint="iron" at={[-side * .75, y, -.027]} size={[1.47, .099, .097]} />)}
    </group>)}
    <Part tint="goldShade" at={[1.58, .83, .25]} size={[.24, .27, .11]} />
    <Part shape="post" tint="iron" at={[1.53, 1.02, .21]} size={[.072, .38, .071]} turn={[0, 0, open ? -.55 : .55]} />
    <Part shape="ball" tint="gold" at={[open ? 1.64 : 1.43, 1.19, .21]} size={[.135, .135, .135]} />
  </>;
}

export function ScenarioScene({ state, onGroundClick, onUse }: {
  state: LocalState;
  onGroundClick: (point: Vec3) => void;
  onUse: (entityId: EntityId, action: Action) => void;
}) {
  const [art] = useState(makeArt);
  const reducedMotion = useRef(false);
  useEffect(() => {
    const preference = window.matchMedia('(prefers-reduced-motion: reduce)');
    const update = () => { reducedMotion.current = preference.matches; };
    update();
    preference.addEventListener('change', update);
    return () => preference.removeEventListener('change', update);
  }, []);
  useEffect(() => () => {
    for (const resource of [...Object.values(art.geometry), ...Object.values(art.material)]) resource.dispose();
  }, [art]);

  function pickGround(event: ThreeEvent<MouseEvent>) {
    event.stopPropagation();
    onGroundClick(event.point.toArray());
  }

  return <ArtContext.Provider value={art}>
    <FollowCamera position={state.player.position} reducedMotion={reducedMotion} />
    <fog attach="fog" args={['#A4BDB0', 28, 72]} />
    <hemisphereLight args={['#DBEEE7', '#525D4D', 1.15]} />
    <directionalLight color={palette.warmLight} position={[-4, 14, 8]} intensity={2.35}
      castShadow shadow-mapSize={[2048, 2048]} shadow-camera-left={-21} shadow-camera-right={21}
      shadow-camera-top={19} shadow-camera-bottom={-19} shadow-camera-far={44} shadow-normalBias={.035} />
    <Landscape />
    <Ruin player={state.player.position} reducedMotion={reducedMotion} />
    <group name="arrival-marker" position={[rules.arrivalCell[0] + .5, 2.03, rules.arrivalCell[1] + .5]}>
      <Part tint="goldShade" at={[0, 0, 0]} size={[.9, .025, .9]} shadow={false} />
      <Part tint="gold" at={[0, .018, 0]} size={[.55, .015, .55]} turn={[0, Math.PI / 4, 0]} shadow={false} />
    </group>
    {SCENARIO.regions.filter(region => !region.requiresBridge || state.bridge === 'active')
      .map(region => <Surface key={region.id} region={region} onClick={pickGround} />)}
    {SCENARIO.entities.map(({ id, position }) => {
      const gate = id === 'gate_1';
      const dragon = id === 'dragon_1';
      const seal = id === 'seal_1';
      return <group key={id} name={id} position={position}>
        {gate ? <Gate open={state.gateOpen} /> : dragon ? <Dragon mood={state.dragon} reducedMotion={reducedMotion} />
          : seal ? <Seal owned={state.sealOwned} /> : <Bell />}
        {!(seal && state.sealOwned) && <mesh geometry={art.geometry.hitbox}
          position={gate ? (state.gateOpen ? [1.54, .88, .26] : [0, .83, .48]) : [0, dragon ? .57 : .77, 0]}
          scale={gate ? (state.gateOpen ? [.4, .88, .42] : [3.3, 1.7, .45]) : dragon ? [1.8, 1.17, 1.77] : [1, 1.55, 1]}
          onClick={(event) => { event.stopPropagation(); onUse(id, primaryAction[id]); }}>
          <meshBasicMaterial visible={false} />
        </mesh>}
      </group>;
    })}
    <Adventurer position={state.player.position} reducedMotion={reducedMotion} />
  </ArtContext.Provider>;
}
