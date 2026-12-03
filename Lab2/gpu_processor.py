import pycuda.autoinit
import pycuda.driver as cuda
from pycuda.compiler import SourceModule
import pycuda.gpuarray as gpuarray
import numpy as np
import pyopencl as cl


# ВАРИАНТ 1: 2D БЛОКИ + 2D ПОТОКИ

CUDA_KERNEL_2D_BLOCKS = """
__global__ void quantize_2d_blocks(unsigned char *img, int width, int height, int n)
{
    // Координаты пикселя (2D индексы)
    int x = blockIdx.x * blockDim.x + threadIdx.x;
    int y = blockIdx.y * blockDim.y + threadIdx.y;
    
    if (x < width && y < height)
    {
        int i = (y * width + x);
        int step = 256 / n;
        for (int c = 0; c < 3; c++) {
            int val = img[i * 3 + c];
            int q = val / step;
            img[i * 3 + c] = q * step + step / 2;
        }
    }
}
"""


# ВАРИАНТ 2: 1D БЛОКИ + 2D ПОТОКИ
CUDA_KERNEL_1D_BLOCKS = """
__global__ void quantize_1d_blocks(unsigned char *img, int width, int height, int n)
{
    //Сетка одномерная, blockIdx.x — номер блока
    // Нам нужно понять, какую строку и столбец блоков он представляет.
    int blocks_per_row = (width + blockDim.x - 1) / blockDim.x;

    int block_x = blockIdx.x % blocks_per_row;
    int block_y = blockIdx.x / blocks_per_row;

    // Потоки внутри блока всё ещё 2D!
    int x = block_x * blockDim.x + threadIdx.x;
    int y = block_y * blockDim.y + threadIdx.y;

    if (x < width && y < height)
    {
        int i = (y * width + x);
        int step = 256 / n;
        for (int c = 0; c < 3; c++) {
            int val = img[i * 3 + c];
            int q = val / step;
            img[i * 3 + c] = q * step + step / 2;
        }
    }
}
"""


def process_cuda(frame, n, mode="2d_blocks"):
    height, width, channels = frame.shape
    host_image = frame.copy()
    device_image = gpuarray.to_gpu(host_image)

    block_x, block_y = 16, 16  # Размер блока потоков

    if mode == "2d_blocks":
        mod = SourceModule(CUDA_KERNEL_2D_BLOCKS)
        kernel = mod.get_function("quantize_2d_blocks")

        grid_x = (width + block_x - 1) // block_x
        grid_y = (height + block_y - 1) // block_y

        # Сетка двумерная
        kernel(device_image, np.int32(width), np.int32(height), np.int32(n),
               block=(block_x, block_y, 1), grid=(grid_x, grid_y, 1))

    elif mode == "1d_blocks":
        mod = SourceModule(CUDA_KERNEL_1D_BLOCKS)
        kernel = mod.get_function("quantize_1d_blocks")

        grid_x_2d = (width + block_x - 1) // block_x
        grid_y_2d = (height + block_y - 1) // block_y
        grid_1d = grid_x_2d * grid_y_2d  # Сетка одномерная (все блоки в линию)

        # Сетка одномерная, но потоки всё ещё 2D
        kernel(device_image, np.int32(width), np.int32(height), np.int32(n),
               block=(block_x, block_y, 1), grid=(grid_1d, 1, 1))

    return device_image.get()


# ВАРИАНТ 3: OpenCL (1D ГРУППЫ + 1D ЭЛЕМЕНТЫ)
OPENCL_KERNEL_1D = """
__kernel void quantize_1d(__global uchar *img, int num_pixels, int n)
{
    // get_global_id(0) — это 1D индекс рабочего элемента
    int i = get_global_id(0); 

    if (i < num_pixels) 
    {
        int step = 256 / n;
        for (int c = 0; c < 3; c++) {
            int val = img[i * 3 + c];
            int q = val / step;
            img[i * 3 + c] = q * step + step / 2;
        }
    }
}
"""


# ВАРИАНТ 4: OpenCL (2D ГРУППЫ + 2D ЭЛЕМЕНТЫ)
OPENCL_KERNEL_2D = """
__kernel void quantize_2d(__global uchar *img, int width, int height, int n)
{
    // get_global_id(0) — X, get_global_id(1) — Y (2D индексы элементов)
    int x = get_global_id(0); 
    int y = get_global_id(1); 

    if (x < width && y < height)
    {
        int i = (y * width + x);
        int step = 256 / n;
        for (int c = 0; c < 3; c++) {
            int val = img[i * 3 + c];
            int q = val / step;
            img[i * 3 + c] = q * step + step / 2;
        }
    }
}
"""

#Глобальные переменные для OpenCL
_opencl_ctx = None
_opencl_queue = None
_opencl_prg_1d = None
_opencl_prg_2d = None

# Буферы для переиспользования
_device_buffer = None
_host_result = None


def _init_opencl(width, height):
    global _opencl_ctx, _opencl_queue, _opencl_prg_1d, _opencl_prg_2d, _device_buffer, _host_result
    if _opencl_ctx is None:
        _opencl_ctx = cl.create_some_context(interactive=False)
        _opencl_queue = cl.CommandQueue(_opencl_ctx)
        _opencl_prg_1d = cl.Program(_opencl_ctx, OPENCL_KERNEL_1D).build()
        _opencl_prg_2d = cl.Program(_opencl_ctx, OPENCL_KERNEL_2D).build()

        # Выделяем буфер
        image_size = width * height * 3
        mf = cl.mem_flags
        _device_buffer = cl.Buffer(_opencl_ctx, mf.READ_WRITE, size=image_size)
        _host_result = np.empty((height, width, 3), dtype=np.uint8)

        print("  [OpenCL] Ядра скомпилированы, буферы выделены.")


def process_opencl(frame, n, mode="2d"):
    height, width, channels = frame.shape
    _init_opencl(width, height)  # Вызывается только при первом кадре

    # Копируем данные нового кадра в уже существующий буфер
    cl.enqueue_copy(_opencl_queue, _device_buffer, frame.ravel())

    if mode == "1d":
        kernel = _opencl_prg_1d.quantize_1d
        num_pixels = height * width
        global_size = (num_pixels,)
        local_size = (256,)
        kernel(_opencl_queue, global_size, local_size, _device_buffer, np.int32(num_pixels), np.int32(n))

    elif mode == "2d":
        kernel = _opencl_prg_2d.quantize_2d
        gx = ((width + 15) // 16) * 16
        gy = ((height + 15) // 16) * 16
        global_size = (gx, gy)
        local_size = (16, 16)

        kernel.set_args(_device_buffer, np.int32(width), np.int32(height), np.int32(n))
        cl.enqueue_nd_range_kernel(_opencl_queue, kernel, global_size, local_size)

    _opencl_queue.finish()
    cl.enqueue_copy(_opencl_queue, _host_result.ravel(), _device_buffer)

    return _host_result.copy()



