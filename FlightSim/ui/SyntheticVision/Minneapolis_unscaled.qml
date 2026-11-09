import QtQuick
import QtQuick3D

Node {
    // Materials
    DefaultMaterial {
        id: defaultMaterial_material
        diffuseColor: "#ffcccccc"
    }
    // end of Materials

    Node {
        id: rootNode
        Model {
            id: plane
            rotation: Qt.quaternion(0.707107, -0.707107, 0, 0)
            scale.x: 100
            scale.y: 100
            scale.z: 100
            source: "meshes/plane.mesh"
            materials: [
                defaultMaterial_material
            ]
        }
    }
}
