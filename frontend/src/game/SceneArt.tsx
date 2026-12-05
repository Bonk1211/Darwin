import { createContext, useContext, useEffect, useState } from 'react';
import type { Vec3 } from './local/types';
import { makeArt, type Art, type Material } from './sceneArtResources';
import type { TemplatePart } from './sceneRecipes';
export type { Art, Material } from './sceneArtResources';
const noRaycast = () => {};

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

/** Render a trusted template description with the shared authored art (no owned resources). */
export function TemplateParts({ parts }: { parts: readonly TemplatePart[] }) {
  return <>{parts.map((part, index) => <Part key={index} shape={part.shape} tint={part.tint}
    at={part.at} size={part.size} turn={part.turn} />)}</>;
}

export function SceneArtProvider({ children }: { children: React.ReactNode }) {
  const [art] = useState(makeArt);
  useEffect(() => () => {
    for (const resource of [...Object.values(art.geometry), ...Object.values(art.material)]) resource.dispose();
  }, [art]);
  return <ArtContext.Provider value={art}>{children}</ArtContext.Provider>;
}
