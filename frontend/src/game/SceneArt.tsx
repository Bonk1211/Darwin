import { createContext, useContext, useEffect, useState } from 'react';
import {
  BoxGeometry, ExtrudeGeometry, Shape, BufferGeometry, CylinderGeometry, ConeGeometry, DoubleSide, Float32BufferAttribute,
  IcosahedronGeometry, LatheGeometry, MeshStandardMaterial, MeshBasicMaterial, SphereGeometry, TorusGeometry, Vector2,
} from 'three';
import { SCENARIO } from './local/scenario';
import type { Vec3 } from './local/types';
const { palette } = SCENARIO;
const noRaycast = () => {};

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
      coin: new CylinderGeometry(.5, .5, 1, 22), ring: new TorusGeometry(.5, .009, 4, 48), wing,
      bell: new LatheGeometry([
        [0, .29], [.12, .26], [.17, .17], [.19, -.05], [.245, -.16],
        [.325, -.21], [.325, -.25], [.27, -.25], [.14, .13], [0, .14],
      ].map(([x, y]) => new Vector2(x, y)), 18),
    },
    material: {
      stone: matte('#BEC6AD'), chalk: matte('#D9D8BD'), sandstone: matte('#B5BAA2'),
      grout: matte('#909D88'), cliff: matte('#496758'), shale: matte('#698572'),
      moss: matte(palette.moss), leaf: matte(palette.foliage), leafTip: matte('#75945A'),
      water: matte('#377A7A', .4), ripple: matte('#A5CFC1', .6),
      distantRock: matte('#7FA79D'), farRock: matte('#A2C3B4'),
      canopy: matte('#286C50'), canopyLight: matte('#5F9457'), canopyGold: matte('#A0B86B'),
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

export type Art = ReturnType<typeof makeArt>;
export type Material = keyof Art['material'];
const ArtContext = createContext<Art | null>(null);

export interface PartProps {
  shape?: keyof Art['geometry'];
  tint: Material;
  at: Vec3;
  size: Vec3;
  turn?: Vec3;
  shadow?: boolean;
}

export function useSceneArt(): Art { return useContext(ArtContext)!; }

export function Part({ shape = 'block', tint, at, size, turn, shadow = true }: PartProps) {
  const art = useSceneArt();
  return <mesh dispose={null} geometry={art.geometry[shape]} material={art.material[tint]}
    position={at} scale={size} rotation={turn} castShadow={shadow} receiveShadow raycast={noRaycast} />;
}

export function SceneArtProvider({ children }: { children: React.ReactNode }) {
  const [art] = useState(makeArt);
  useEffect(() => () => {
    for (const resource of [...Object.values(art.geometry), ...Object.values(art.material)]) resource.dispose();
  }, [art]);
  return <ArtContext.Provider value={art}>{children}</ArtContext.Provider>;
}
