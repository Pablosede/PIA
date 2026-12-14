
import os
os.environ["XLA_FLAGS"] = "--xla_gpu_cuda_data_dir=/usr/lib/cuda"
os.environ["TF_CPP_MIN_LOG_LEVEL"] = "2"

import tensorflow as tf

ROOT_DIR= 'rps_dataset/train'
rock_dir = os.path.join(ROOT_DIR, 'dataset/rock')
paper_dir = os.path.join(ROOT_DIR, 'dataset/paper')
scissors_dir = os.path.join(ROOT_DIR, 'dataset/scissors')

print('imagenes totales de piedra:', len(os.listdir(rock_dir)))
print('imagenes totales de papel:', len(os.listdir(paper_dir)))
print('imagenes totales de tijera:', len(os.listdir(scissors_dir)))

rock_files = os.listdir(rock_dir)
print(rock_files[:10])

paper_files = os.listdir(paper_dir)
print(paper_files[:10])

scissors_files = os.listdir(scissors_dir)
print(scissors_files[:10])

import matplotlib.pyplot as plt
import matplotlib.image as mpimg

pic_index = 2

next_rock = [os.path.join(rock_dir, fname)
                for fname in rock_files[pic_index-2:pic_index]]
next_paper = [os.path.join(paper_dir, fname)
                for fname in paper_files[pic_index-2:pic_index]]
next_scissors = [os.path.join(scissors_dir, fname)
                for fname in scissors_files[pic_index-2:pic_index]]
fig,axs=plt.subplots(3, 2)
for i, img_path in enumerate(next_rock+next_paper+next_scissors):
  img = mpimg.imread(img_path)
  print(img_path)
  subfigura=axs[i//2][i%2]
  subfigura.imshow(img)
  subfigura.axis('Off')
  subfigura.set_title(img_path.split('/')[-2:],fontsize=8)
plt.show()

# con el método tf.keras.preprocessing.image_dataset_from_directory,
# carga el dataset:
train_dataset = tf.keras.preprocessing.image_dataset_from_directory(
    ROOT_DIR,
    shuffle=True,
    batch_size=32,
    image_size=(150,150),
    labels='inferred',
    label_mode='categorical' #Multiclase
)

# crea un modelo secuencial para aumentación de datos
# utiliza las capas Rescaling, RandomFlip, RandomRotation, RandomZoom
data_augmentation = tf.keras.Sequential([
    tf.keras.layers.Rescaling(1/255),
    tf.keras.layers.RandomFlip("horizontal"),
    tf.keras.layers.RandomRotation(0.2),
    tf.keras.layers.RandomZoom(0.2)
])

# Crear un modelo de keras incluyendo:
# la capa de aumentación
# dos convoluciones con su cala de pooling Max
# una capa densa con activación softmax
model = tf.keras.Sequential([
    data_augmentation,
    tf.keras.layers.Conv2D(64, (3, 3), activation='relu'),
    tf.keras.layers.MaxPooling2D(2, 2),
    tf.keras.layers.Conv2D(64, (3, 3), activation='relu'),
    tf.keras.layers.MaxPooling2D(2, 2),
    tf.keras.layers.Flatten(),
    tf.keras.layers.Dense(3, activation='softmax'),
])

# imprime el resumen del modelo
model.summary()


# compila
model.compile(optimizer='adam', loss='categorical_crossentropy', metrics=['accuracy'])

# entrena
history = model.fit(train_dataset, epochs=10, batch_size=32)


#Termina la base del ejercicio
# muestra las curvas de entrenamiento
# evalua sobre el conjunto de test (validation)
# predice las imágenes del directorio extras


# 1 Ejercicio: Guardar el modelo (para no entrenar todo el rato)

# 2 Ejercicio: En otro script, cargar nuestro dataset común, probar fit con el modelo que hemos definido,
# probrar con nuevos modelos(p. ej. añadir capa(s), densa(s) de x unidades antes de la salida
# evaluar con datos que no haya visto el modelo

# 3 Ejercicio: Poner en producción ek modelo con opencv -> levantar la camara y cada frame pasarlo a inferencia y mostrar en un rectángulo la predicción (piedra, papel, tijera)