Rails.application.routes.draw do
  root 'desk#index'
  get 'data', to: 'desk#data'
  post 'lots/:code/examine',to:'desk#examine',as: :examine
  get 'history',to:'desk#history'

end
